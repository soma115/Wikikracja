/**
 * On-device Polish dictation for the survey description field, powered by TinyASR.
 *
 * Audio is captured only after the user presses the microphone button and is
 * processed in a Worker. The WASM runtime and models are version-pinned and
 * cached by the browser; no audio is uploaded.
 */
(function () {
    'use strict';

    const TINYASR_REVISION = 'c2e03f26442ab2e4b9e14c3919a85eede2f86d84';
    const MODEL_REVISION = '0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239';
    const MODEL_FILE = 'pl-cs-sk.tzf';
    const CACHE_NAME = `wikikracja-tinyasr-${TINYASR_REVISION}-${MODEL_REVISION}`;
    const WASM_URL = `https://raw.githubusercontent.com/dkaraush/tinyasr/${TINYASR_REVISION}/web/tinyasr.wasm`;
    const MODEL_BASE = `https://huggingface.co/TelegramMessenger/TinyASR/resolve/${MODEL_REVISION}/models/`;
    const VAD_URL = `${MODEL_BASE}silero_vad.onnx.gz`;
    const MODEL_URL = `${MODEL_BASE}${MODEL_FILE}.gz`;
    function getConfig() {
        return document.querySelector('[data-survey-description-dictation]');
    }

    const WORKER_SOURCE = `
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
    } else if (data.type === 'stop' && session) {
      const events = decodeEvents(ex.tinyasr_session_finish(session));
      ex.tinyasr_session_free(session);
      session = null;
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

    let control;
    let focusedField = null;
    let activeField = null;
    let worker = null;
    let enginePromise = null;
    let mic = null;
    let ready = false;
    let busy = false;
    let sessionStarted = false;
    let pendingAudio = [];
    let committedWords = [];
    let partialWords = [];
    let hideTimer = 0;

    function getLabels(config = getConfig()) {
        return {
            start: config?.dataset.dictationLabel || 'Dictate',
            startTitle: config?.dataset.dictationStartTitle || 'Dictate in Polish on this device',
            stop: config?.dataset.dictationStop || 'Stop',
            stopTitle: config?.dataset.dictationStopTitle || 'Stop dictation',
            loading: config?.dataset.dictationLoading || 'Loading',
            downloading: config?.dataset.dictationDownloading || 'Downloading the Polish speech model (about 35 MB on first use)',
            finishing: config?.dataset.dictationFinishing || 'Finishing',
            starting: config?.dataset.dictationStarting || 'Allow microphone',
            finishingTitle: config?.dataset.dictationFinishingTitle || 'Finishing speech recognition',
            inserted: config?.dataset.dictationInserted || 'Recognized text inserted.',
            unsupported: config?.dataset.dictationUnsupported || 'Dictation requires HTTPS and a browser that supports WebAssembly and AudioWorklet.',
            engineError: config?.dataset.dictationEngineError || 'TinyASR could not start in this browser.',
            decompressionError: config?.dataset.dictationDecompressionError || 'This browser cannot unpack the speech model.',
            timeout: config?.dataset.dictationTimeout || 'Loading TinyASR took too long.'
        };
    }

    let labels = getLabels();

    function isEditableField(node) {
        const config = getConfig();
        return node instanceof HTMLElement &&
            node.matches('.tw-richtext-input[contenteditable="true"]') &&
            Boolean(config?.contains(node));
    }

    function showSurveyDescriptionControl() {
        const field = getConfig()?.querySelector('.tw-richtext-input[contenteditable="true"]');
        if (isEditableField(field)) showControl(field);
    }

    function wordsText(words) {
        return (words || []).map((word, index) =>
            `${index && !word.join ? ' ' : ''}${word.text || ''}`
        ).join('');
    }

    function applyEvents(events, state) {
        for (const event of events || []) {
            if (event.type === 'commit') (state ? state.committedWords : committedWords).push(...event.words);
            else if (event.type === 'replace') {
                if (state) state.committedWords = event.words || [];
                else committedWords = event.words || [];
            } else if (event.type === 'partial') {
                const words = [...(event.open || []), ...(event.tail || [])];
                if (state) state.partialWords = words;
                else partialWords = words;
            }
        }
    }

    function createControl() {
        control = document.createElement('button');
        control.type = 'button';
        control.className = 'tw-btn tw-btn-secondary tw-dictation-control';
        control.setAttribute('aria-label', labels.startTitle);
        control.setAttribute('aria-pressed', 'false');
        control.title = labels.startTitle;
        control.innerHTML = '<i class="fas fa-microphone" aria-hidden="true"></i><span></span>';
        control.querySelector('span').textContent = labels.start;
        control.addEventListener('pointerdown', event => {
            if (event.pointerType === 'mouse') event.preventDefault();
        });
        control.addEventListener('click', handleControlClick);
        control.addEventListener('focus', () => clearTimeout(hideTimer));
        document.body.appendChild(control);
    }

    function positionControl() {
        if (!control || !focusedField?.isConnected) return;
        const rect = focusedField.getBoundingClientRect();
        const width = control.offsetWidth || 116;
        const height = control.offsetHeight || 36;
        const left = Math.max(8, Math.min(window.innerWidth - width - 8, rect.right - width));
        const top = rect.top > height + 8 ? rect.top - height - 6 : rect.bottom + 6;
        control.style.setProperty('--tw-dictation-left', `${left}px`);
        control.style.setProperty('--tw-dictation-top', `${Math.max(8, Math.min(window.innerHeight - height - 8, top))}px`);
    }

    function showControl(field) {
        labels = getLabels();
        if (!control) createControl();
        setControlState(
            busy ? labels.stop : labels.start,
            busy ? labels.stopTitle : labels.startTitle,
            busy
        );
        focusedField = field;
        control.classList.remove('tw-d-none');
        positionControl();
    }

    function scheduleHide() {
        clearTimeout(hideTimer);
        if (getConfig()) {
            showSurveyDescriptionControl();
            return;
        }
        hideTimer = setTimeout(() => {
            if (!busy && !control.matches(':focus') && !isEditableField(document.activeElement)) {
                control.classList.add('tw-d-none');
                focusedField = null;
            }
        }, 180);
    }

    function setControlState(label, title, pressed) {
        control.querySelector('span').textContent = label;
        control.title = title;
        control.setAttribute('aria-label', title);
        control.setAttribute('aria-pressed', String(pressed));
        control.classList.toggle('tw-dictation-control--active', pressed);
        control.querySelector('i').className = `fas ${pressed ? 'fa-stop' : 'fa-microphone'}`;
        positionControl();
    }

    function cacheStorage() {
        return ('caches' in window) ? caches.open(CACHE_NAME) : Promise.resolve(null);
    }

    async function fetchAsset(url, label) {
        const cache = await cacheStorage();
        const cached = cache && await cache.match(url);
        if (cached) return cached.arrayBuffer();

        const response = await fetch(url, { mode: 'cors', credentials: 'omit' });
        if (!response.ok) throw new Error(`${label}: HTTP ${response.status}`);
        const total = Number(response.headers.get('content-length')) || 0;
        if (response.body?.getReader) {
            const reader = response.body.getReader();
            const chunks = [];
            let loaded = 0;
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                chunks.push(value);
                loaded += value.byteLength;
                if (total) setControlState(
                    `${Math.round(loaded / total * 100)}%`,
                    `Pobieranie ${label}: ${Math.round(loaded / total * 100)}%`,
                    false
                );
            }
            const blob = new Blob(chunks);
            if (cache) await cache.put(url, new Response(blob, {
                headers: { 'Content-Type': response.headers.get('content-type') || 'application/octet-stream' }
            }));
            return blob.arrayBuffer();
        }
        const buffer = await response.arrayBuffer();
        if (cache) await cache.put(url, new Response(buffer));
        return buffer;
    }

    async function gunzip(buffer) {
        const bytes = new Uint8Array(buffer, 0, Math.min(buffer.byteLength, 2));
        if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return buffer;
        if (!('DecompressionStream' in window)) throw new Error(labels.decompressionError);
        return new Response(new Blob([buffer]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    }

    function createWorker() {
        const url = URL.createObjectURL(new Blob([WORKER_SOURCE], { type: 'text/javascript' }));
        const instance = new Worker(url);
        const release = () => URL.revokeObjectURL(url);
        instance.addEventListener('message', release, { once: true });
        instance.addEventListener('error', release, { once: true });
        return instance;
    }

    async function loadEngine() {
        if (ready) return;
        if (enginePromise) return enginePromise;
        enginePromise = loadEngineOnce();
        try {
            await enginePromise;
        } catch (error) {
            worker?.terminate();
            worker = null;
            ready = false;
            throw error;
        } finally {
            enginePromise = null;
        }
    }

    async function loadEngineOnce() {
        if (!worker) {
            worker = createWorker();
            worker.addEventListener('message', handleWorkerMessage);
            worker.addEventListener('error', () => fail(labels.engineError));
        }
        if (ready) return;
        setControlState(labels.loading, labels.downloading, false);
        const [wasm, modelGzip, vadGzip] = await Promise.all([
            fetchAsset(WASM_URL, 'TinyASR WASM'),
            fetchAsset(MODEL_URL, 'modelu polskiego'),
            fetchAsset(VAD_URL, 'modelu VAD')
        ]);
        const [model, vad] = await Promise.all([gunzip(modelGzip), gunzip(vadGzip)]);
        await new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(new Error(labels.timeout)), 120000);
            const onError = () => {
                clearTimeout(timeout);
                worker.removeEventListener('message', onMessage);
                reject(new Error(labels.engineError));
            };
            const onMessage = event => {
                if (event.data.type === 'ready') {
                    clearTimeout(timeout);
                    worker.removeEventListener('message', onMessage);
                    worker.removeEventListener('error', onError);
                    ready = true;
                    resolve();
                } else if (event.data.type === 'error') {
                    clearTimeout(timeout);
                    worker.removeEventListener('message', onMessage);
                    worker.removeEventListener('error', onError);
                    reject(new Error(event.data.message));
                }
            };
            worker.addEventListener('message', onMessage);
            worker.addEventListener('error', onError, { once: true });
            worker.postMessage({ type: 'init', wasm, model, vad }, [wasm, model, vad]);
        });
    }

    function openMicrophone() {
        const stream = navigator.mediaDevices.getUserMedia({ audio: true });
        return stream.then(async mediaStream => {
            const context = new AudioContext();
            const workletUrl = URL.createObjectURL(new Blob([`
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
registerProcessor('wk-tinyasr-resampler', P);`], { type: 'text/javascript' }));
            try {
                await context.audioWorklet.addModule(workletUrl);
                const source = context.createMediaStreamSource(mediaStream);
                const processor = new AudioWorkletNode(context, 'wk-tinyasr-resampler');
                const mute = context.createGain();
                mute.gain.value = 0;
                processor.port.onmessage = event => {
                    if (!event.data?.length) return;
                    const chunk = event.data;
                    if (worker && ready && sessionStarted) {
                        worker.postMessage({ type: 'audio', chunk }, [chunk.buffer]);
                    } else if (busy) {
                        pendingAudio.push(chunk);
                    }
                };
                source.connect(processor).connect(mute).connect(context.destination);
                if (context.state === 'suspended') await context.resume();
                return { stream: mediaStream, context, source, processor, mute };
            } catch (error) {
                mediaStream.getTracks().forEach(track => track.stop());
                await context.close();
                throw error;
            } finally {
                URL.revokeObjectURL(workletUrl);
            }
        });
    }

    async function handleControlClick() {
        if (busy) {
            stopDictation();
            return;
        }
        activeField = focusedField;
        if (!isEditableField(activeField)) return;
        busy = true;
        control.disabled = false;
        control.setAttribute('aria-busy', 'true');
        setControlState(labels.starting, labels.stopTitle, true);
        committedWords = [];
        partialWords = [];
        try {
            if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia ||
                !window.AudioWorkletNode || !window.WebAssembly || !window.Worker) {
                throw new Error(labels.unsupported);
            }
            mic = await openMicrophone();
            if (!busy) {
                closeMicrophone();
                return;
            }
            await loadEngine();
            if (!busy) {
                closeMicrophone();
                return;
            }
            worker.postMessage({ type: 'start' });
            sessionStarted = true;
            for (const chunk of pendingAudio) {
                worker.postMessage({ type: 'audio', chunk }, [chunk.buffer]);
            }
            pendingAudio = [];
            control.disabled = false;
            control.setAttribute('aria-busy', 'false');
            setControlState(labels.stop, labels.stopTitle, true);
        } catch (error) {
            if (busy) fail(error.message || labels.engineError);
        }
    }

    function closeMicrophone() {
        if (!mic) return;
        mic.stream.getTracks().forEach(track => track.stop());
        mic.source.disconnect();
        mic.processor.disconnect();
        mic.mute.disconnect();
        mic.context.close().catch(() => {});
        mic = null;
    }

    function stopDictation() {
        if (!busy) return;
        setControlState(labels.finishing, labels.finishingTitle, true);
        closeMicrophone();
        if (worker && ready && sessionStarted) worker.postMessage({ type: 'stop' });
        else finishDictation();
    }

    function insertText(field, text) {
        if (!field || !field.isConnected || !text) return false;
        field.focus({ preventScroll: true });
        if (field.isContentEditable || field.matches('[contenteditable="true"]')) {
            const selection = window.getSelection();
            if (!selection) return;
            if (!selection.rangeCount || !field.contains(selection.anchorNode)) {
                const range = document.createRange();
                range.selectNodeContents(field);
                range.collapse(false);
                selection.removeAllRanges();
                selection.addRange(range);
            }
            const range = selection.getRangeAt(0);
            const configuredMax = Number(field.closest('[data-max-length]')?.dataset.maxLength);
            const chatMax = Number(window.SITE_SETTINGS?.messageMaxLength) ||
                Number(JSON.parse(document.getElementById('chat-message-max-length')?.textContent || '0')) ||
                Number(JSON.parse(document.getElementById('ec-chat-message-max-length')?.textContent || '0')) ||
                500;
            const maxLength = configuredMax || (field.id === 'message-input' ? chatMax : Infinity);
            const selectedLength = selection.toString().length;
            const allowed = Number.isFinite(maxLength)
                ? Math.max(0, maxLength - field.textContent.length + selectedLength)
                : text.length;
            text = text.slice(0, allowed);
            if (!text) return false;
            range.deleteContents();
            const node = document.createTextNode(text);
            range.insertNode(node);
            range.setStartAfter(node);
            range.collapse(true);
            selection.removeAllRanges();
            selection.addRange(range);
        } else {
            const start = Number.isInteger(field.selectionStart) ? field.selectionStart : field.value.length;
            const end = Number.isInteger(field.selectionEnd) ? field.selectionEnd : start;
            const max = Number(field.maxLength);
            const allowed = max > 0 ? Math.max(0, max - field.value.length + end - start) : text.length;
            const inserted = text.slice(0, allowed);
            if (!inserted) return false;
            text = inserted;
            if (typeof field.setRangeText === 'function' && Number.isInteger(field.selectionStart)) {
                field.setRangeText(inserted, start, end, 'end');
            } else {
                field.value = `${field.value.slice(0, start)}${inserted}${field.value.slice(end)}`;
            }
        }
        field.dispatchEvent(new InputEvent('input', {
            bubbles: true,
            inputType: 'insertText',
            data: text
        }));
        return true;
    }

    function finishDictation() {
        const text = wordsText([...committedWords, ...partialWords]).trim();
        const inserted = text && insertText(activeField, text);
        activeField = null;
        committedWords = [];
        partialWords = [];
        busy = false;
        sessionStarted = false;
        pendingAudio = [];
        control.disabled = false;
        control.setAttribute('aria-busy', 'false');
        setControlState(labels.start, labels.startTitle, false);
        if (inserted) window.showToast?.(labels.inserted);
        scheduleHide();
    }

    function fail(message) {
        closeMicrophone();
        busy = false;
        sessionStarted = false;
        pendingAudio = [];
        control.disabled = false;
        control.setAttribute('aria-busy', 'false');
        setControlState(labels.start, labels.startTitle, false);
        window.showToast?.(message);
        scheduleHide();
    }

    function handleWorkerMessage({ data }) {
        if (data.type === 'ready') {
            ready = true;
        } else if (data.type === 'listening') {
            control.setAttribute('aria-busy', 'false');
        } else if (data.type === 'events') {
            applyEvents(data.events);
        } else if (data.type === 'finished') {
            sessionStarted = false;
            applyEvents(data.events);
            finishDictation();
        } else if (data.type === 'error') {
            fail(data.message);
        }
    }

    document.addEventListener('focusin', event => {
        const field = event.target.closest?.('.tw-richtext-input[contenteditable="true"]');
        if (isEditableField(field)) showControl(field);
    });
    document.addEventListener('focusout', scheduleHide);
    window.addEventListener('resize', positionControl);
    window.addEventListener('scroll', positionControl, true);
    document.addEventListener('wk:page-content-loaded', () => {
        if (busy && !getConfig()?.contains(activeField)) stopDictation();
        if (isEditableField(document.activeElement)) showControl(document.activeElement);
        else scheduleHide();
    });
    document.addEventListener('visibilitychange', () => {
        if (document.hidden && busy) stopDictation();
    });

    showSurveyDescriptionControl();
    window.WikikracjaDictation = { isEditableField, wordsText, applyEvents, insertText };
})();
