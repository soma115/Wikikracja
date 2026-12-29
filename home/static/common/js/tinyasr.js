/**
 * Shared TinyASR runtime for on-device Polish speech recognition.
 *
 * Used by the chat dictation control and by meeting transcription. The WASM
 * runtime and models are version-pinned, downloaded lazily and cached by the
 * browser; this runtime performs no additional audio upload. The module only
 * uses `export` prefixed declarations so tests can strip them and evaluate
 * the source in jsdom.
 */

export const TINYASR_REVISION = 'c2e03f26442ab2e4b9e14c3919a85eede2f86d84';
export const MODEL_REVISION = '0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239';
export const MODEL_FILE = 'pl-cs-sk.tzf';
export const WASM_URL = `https://raw.githubusercontent.com/dkaraush/tinyasr/${TINYASR_REVISION}/web/tinyasr.wasm`;
export const MODEL_BASE = `https://huggingface.co/TelegramMessenger/TinyASR/resolve/${MODEL_REVISION}/models/`;
export const VAD_URL = `${MODEL_BASE}silero_vad.onnx.gz`;
export const MODEL_URL = `${MODEL_BASE}${MODEL_FILE}.gz`;
export const CACHE_NAME = `wikikracja-tinyasr-${TINYASR_REVISION}-${MODEL_REVISION}`;

export const TINYASR_WORKER_SOURCE = `
let ex, memory, models, session;
const encoder = new TextEncoder();
const decoder = new TextDecoder();
const bytes = () => new Uint8Array(memory.buffer);
function readString(ptr) {
  if (!ptr) return '';
  const b = bytes();
  let end = ptr;
  while (b[end]) end++;
  return decoder.decode(b.subarray(ptr, end));
}
function copyToWasm(value) {
  const b = value instanceof Uint8Array ? value : new Uint8Array(value);
  const ptr = ex.tinyasr_alloc(b.length);
  bytes().set(b, ptr);
  return [ptr, b.length];
}
function free([ptr, length]) { ex.tinyasr_dealloc(ptr, length); }
function decodeEvents(raw) {
  if (!raw) return [];
  const parsed = JSON.parse(readString(raw));
  return Array.isArray(parsed) ? parsed : [parsed];
}
function loadModel(asrBytes, vadBytes) {
  const asr = copyToWasm(asrBytes);
  const vad = copyToWasm(vadBytes);
  const err = ex.tinyasr_alloc(512);
  const model = ex.tinyasr_load(asr[0], asr[1], vad[0], vad[1], err, 512);
  const reason = readString(err);
  free(asr);
  free(vad);
  ex.tinyasr_dealloc(err, 512);
  if (!model) throw new Error(reason || 'TinyASR nie załadował modelu.');
  return model;
}
function startSession(model, language) {
  const lang = copyToWasm(encoder.encode(language + '\\0'));
  const err = ex.tinyasr_alloc(512);
  const ptr = ex.tinyasr_session_new(model, lang[0], ex.tinyasr_clock(), 1, 0, err, 512);
  const reason = readString(err);
  free(lang);
  ex.tinyasr_dealloc(err, 512);
  if (!ptr) throw new Error(reason || 'Nie udało się rozpocząć rozpoznawania.');
  return ptr;
}
function pushAudio(chunk) {
  const pcm = new Float32Array(chunk);
  const ptr = ex.tinyasr_alloc(pcm.length * 4);
  new Float32Array(memory.buffer, ptr, pcm.length).set(pcm);
  let events;
  try { events = decodeEvents(ex.tinyasr_session_push(session, ptr, pcm.length)); }
  finally { ex.tinyasr_dealloc(ptr, pcm.length * 4); }
  postMessage({ type: 'events', events });
}
self.onmessage = async ({ data }) => {
  try {
    if (data.type === 'init') {
      const result = await WebAssembly.instantiate(data.wasm, {
        env: { now: () => performance.now() / 1000 }
      });
      ex = result.instance.exports;
      memory = ex.memory;
      models = loadModel(new Uint8Array(data.model), new Uint8Array(data.vad));
      postMessage({ type: 'ready' });
    } else if (data.type === 'start') {
      if (session) ex.tinyasr_session_free(session);
      session = startSession(models, 'pl');
      postMessage({ type: 'listening' });
    } else if (data.type === 'audio' && session) {
      pushAudio(data.chunk);
    } else if (data.type === 'stop') {
      // Always answer exactly once per stop, even without a live session:
      // consumers pair stop/finished 1:1 when rotating utterance segments.
      let events = [];
      if (session) {
        events = decodeEvents(ex.tinyasr_session_finish(session));
        ex.tinyasr_session_free(session);
        session = null;
      }
      postMessage({ type: 'finished', events });
    } else if (data.type === 'dispose') {
      if (session) ex.tinyasr_session_free(session);
      if (models) ex.tinyasr_free(models);
      close();
    }
  } catch (error) {
    postMessage({ type: 'error', message: String(error && error.message || error) });
  }
};
`;

// AudioWorklet resampling any context rate down to 16 kHz mono Float32
// chunks of 640 samples, transferred to the main thread.
export const TINYASR_RESAMPLER_SOURCE = `
class P extends AudioWorkletProcessor {
  constructor() { super(); this.r = sampleRate / 16000; this.t = 0; this.p = 0; this.q = 0; this.o = []; }
  process(inputs) {
    const c = inputs[0] && inputs[0][0];
    if (!c) return true;
    const n = c.length, x = new Float32Array(n), r = this.r;
    for (let j = 0; j < n; j++) {
      const a = j ? c[j - 1] : this.p, b = c[j], d = j + 1 < n ? c[j + 1] : b;
      x[j] = r >= 2 ? (a + b + d) / 3 : b;
    }
    let t = this.t;
    while (t < n - 1) {
      const k = Math.floor(t), f = t - k, a = k < 0 ? this.q : x[k];
      this.o.push(a + (x[k + 1] - a) * f);
      t += r;
    }
    this.t = t - n; this.p = c[n - 1]; this.q = x[n - 1];
    while (this.o.length >= 640) {
      const out = Float32Array.from(this.o.splice(0, 640));
      this.port.postMessage(out, [out.buffer]);
    }
    return true;
  }
}
registerProcessor('wk-tinyasr-resampler', P);`;

export function tinyAsrSupported() {
    return Boolean(window.isSecureContext && window.Worker && window.WebAssembly &&
        window.AudioWorkletNode && window.AudioContext);
}

export function wordsText(words) {
    return (words || []).map((word, index) =>
        `${index && !word.join ? ' ' : ''}${word.text || ''}`
    ).join('');
}

// Mutates state {committedWords, partialWords} with incremental ASR events.
export function applyEvents(events, state) {
    for (const event of events || []) {
        if (event.type === 'commit') state.committedWords.push(...event.words);
        else if (event.type === 'replace') state.committedWords = event.words || [];
        else if (event.type === 'partial') state.partialWords = [...(event.open || []), ...(event.tail || [])];
    }
}

function tinyAsrError(code, message) {
    const error = new Error(message || code);
    error.code = code;
    return error;
}

// Cache API is a best-effort optimization: any failure to open, read or
// write the cache degrades to a plain download instead of aborting use.
async function cacheStorage() {
    if (!('caches' in window)) return null;
    try {
        return await caches.open(CACHE_NAME);
    } catch (_) {
        return null;
    }
}

export async function fetchAsset(url, onProgress) {
    const cache = await cacheStorage();
    if (cache) {
        try {
            const cached = await cache.match(url);
            if (cached) return cached.arrayBuffer();
        } catch (_) { /* cache read failure is non-fatal */ }
    }

    const response = await fetch(url, { mode: 'cors', credentials: 'omit' });
    if (!response.ok) throw tinyAsrError('download', `${url}: HTTP ${response.status}`);
    const total = Number(response.headers.get('content-length')) || 0;
    let buffer;
    if (response.body?.getReader) {
        const reader = response.body.getReader();
        const chunks = [];
        let loaded = 0;
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            chunks.push(value);
            loaded += value.byteLength;
            if (total && onProgress) onProgress(loaded, total);
        }
        buffer = await new Blob(chunks).arrayBuffer();
    } else {
        buffer = await response.arrayBuffer();
    }
    if (cache) {
        try {
            await cache.put(url, new Response(buffer, {
                headers: { 'Content-Type': response.headers.get('content-type') || 'application/octet-stream' }
            }));
        } catch (_) { /* cache write failure is non-fatal */ }
    }
    return buffer;
}

export async function gunzip(buffer) {
    const bytes = new Uint8Array(buffer, 0, Math.min(buffer.byteLength, 2));
    if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return buffer;
    if (!('DecompressionStream' in window)) throw tinyAsrError('decompression');
    return new Response(new Blob([buffer]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}

export function createWorker() {
    const url = URL.createObjectURL(new Blob([TINYASR_WORKER_SOURCE], { type: 'text/javascript' }));
    const instance = new Worker(url);
    const release = () => URL.revokeObjectURL(url);
    instance.addEventListener('message', release, { once: true });
    instance.addEventListener('error', release, { once: true });
    return instance;
}

/**
 * One TinyASR worker instance with the model loaded. Consumers attach their
 * own message listener for session events; the engine only owns asset
 * download, worker startup and the init handshake.
 */
export class TinyAsrEngine {
    constructor(onMessage, onError) {
        this.worker = null;
        this.ready = false;
        this.loadPromise = null;
        this.onMessage = onMessage || null;
        this.onError = onError || null;
    }

    createWorker() {
        const worker = createWorker();
        if (this.onMessage) worker.addEventListener('message', (event) => this.onMessage(event.data));
        if (this.onError) worker.addEventListener('error', () => this.onError());
        return worker;
    }

    load({ timeoutMs = 120000, onProgress } = {}) {
        if (this.ready) return Promise.resolve();
        if (!this.loadPromise) {
            this.loadPromise = this.loadOnce(timeoutMs, onProgress).catch((error) => {
                this.disposeWorker();
                throw error;
            }).finally(() => {
                this.loadPromise = null;
            });
        }
        return this.loadPromise;
    }

    async loadOnce(timeoutMs, onProgress) {
        if (!this.worker) this.worker = this.createWorker();
        const [wasm, modelGzip, vadGzip] = await Promise.all([
            fetchAsset(WASM_URL, onProgress && ((loaded, total) => onProgress('wasm', loaded, total))),
            fetchAsset(MODEL_URL, onProgress && ((loaded, total) => onProgress('model', loaded, total))),
            fetchAsset(VAD_URL, onProgress && ((loaded, total) => onProgress('vad', loaded, total)))
        ]);
        const [model, vad] = await Promise.all([gunzip(modelGzip), gunzip(vadGzip)]);
        const worker = this.worker;
        await new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(tinyAsrError('timeout')), timeoutMs);
            const cleanup = () => {
                clearTimeout(timeout);
                worker.removeEventListener('message', onMessage);
                worker.removeEventListener('error', onError);
            };
            const onError = () => {
                cleanup();
                reject(tinyAsrError('engine'));
            };
            const onMessage = (event) => {
                if (event.data.type === 'ready') {
                    cleanup();
                    this.ready = true;
                    resolve();
                } else if (event.data.type === 'error') {
                    cleanup();
                    reject(tinyAsrError('engine', event.data.message));
                }
            };
            worker.addEventListener('message', onMessage);
            worker.addEventListener('error', onError, { once: true });
            worker.postMessage({ type: 'init', wasm, model, vad }, [wasm, model, vad]);
        });
    }

    start() {
        if (this.worker && this.ready) this.worker.postMessage({ type: 'start' });
    }

    push(chunk) {
        if (this.worker && this.ready) this.worker.postMessage({ type: 'audio', chunk }, [chunk.buffer]);
    }

    stop() {
        if (this.worker && this.ready) this.worker.postMessage({ type: 'stop' });
    }

    disposeWorker() {
        if (this.worker) this.worker.terminate();
        this.worker = null;
        this.ready = false;
    }
}
