/**
 * @file
 * Meeting transcription: global on/off toggle (mounted in the meetings module)
 * plus per-participant microphone capture. While transcription is active, every connected client
 * records its own published LiveKit microphone track in ~30s WAV segments and
 * uploads them to the backend, which transcribes them (ElevenLabs Scribe by
 * default, NVIDIA Riva NIM as fallback) and appends the text to the daily
 * board document. The server auto-disables transcription after 10 minutes
 * without recognized speech.
 *
 * The shared on/off state arrives over the singleton chat WebSocket
 * (`transcription_state` messages) and is re-fetched over REST on load, so the
 * blinking indicator works even before the socket opens.
 *
 * citizens_list.js announces microphone availability through the
 * `wk:citizens-audio-mic` CustomEvent ({track, active}) — this module never
 * touches the LiveKit room directly.
 */

import { getSharedWebSocket } from '../../chat/js/websocket-manager.js';

const SEGMENT_MS = 30000;
const MIN_SEGMENT_SECONDS = 1;
const PREFERRED_SAMPLE_RATE = 16000;

function getCsrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
}

function encodeWav(samples, sampleRate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const writeString = (offset, text) => {
        for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
    };
    writeString(0, 'RIFF');
    view.setUint32(4, 36 + samples.length * 2, true);
    writeString(8, 'WAVE');
    writeString(12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeString(36, 'data');
    view.setUint32(40, samples.length * 2, true);
    let offset = 44;
    for (let i = 0; i < samples.length; i += 1) {
        const clamped = Math.max(-1, Math.min(1, samples[i]));
        view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
        offset += 2;
    }
    return buffer;
}

function concatChunks(chunks) {
    let length = 0;
    chunks.forEach((chunk) => { length += chunk.length; });
    const samples = new Float32Array(length);
    let offset = 0;
    chunks.forEach((chunk) => {
        samples.set(chunk, offset);
        offset += chunk.length;
    });
    return samples;
}

function initializeTranscription() {
    // Endpoint configuration lives on the hx-preserved <head> script tag: the
    // recorder must keep working while the user is outside the meetings module,
    // where the toggle button is not mounted at all.
    const configScript = document.getElementById('meeting-transcription-script');
    if (!configScript || window.wkTranscriptionInitialized) return;
    window.wkTranscriptionInitialized = true;

    const stateUrl = configScript.dataset.stateUrl;
    const toggleUrl = configScript.dataset.toggleUrl;
    const segmentUrl = configScript.dataset.segmentUrl;

    let active = false;
    let configured = false;
    let roomActive = false;
    let micTrack = null;
    let micWanted = false;
    let recorder = null;

    const applyButtonState = () => {
        const canActivate = configured && roomActive;
        const unavailable = !active && !canActivate;
        let configurationLabel = '';
        document.querySelectorAll('[data-transcription-toggle]').forEach((button) => {
            const label = active
                ? button.dataset.labelOn
                : !configured
                    ? button.dataset.labelUnavailableConfiguration || button.dataset.labelOff
                    : !roomActive
                        ? button.dataset.labelUnavailableMeeting || button.dataset.labelOff
                        : button.dataset.labelOff;
            configurationLabel = button.dataset.labelUnavailableConfiguration || configurationLabel;
            button.setAttribute('aria-label', label);
            button.setAttribute('title', label);
            button.setAttribute('aria-pressed', String(active));
            button.classList.toggle('tw-btn-primary', !active && !unavailable);
            button.classList.toggle('tw-btn-secondary', unavailable);
            button.classList.toggle('tw-btn-success', active);
            button.classList.toggle('tw-disabled', unavailable);
            button.classList.toggle('tw-transcription-active', active);
            button.querySelector('[data-transcription-icon]')?.classList.toggle('tw-transcription-blink', active);
            button.disabled = unavailable;
        });
        // The unavailable state is flagged on the shared controls hint with a
        // dedicated attribute — never inside the fixed-height button itself.
        // Visibility is the CSS OR of every module's flag, so independent
        // writers never override each other. The hint text is the static shared
        // people-requirement; only a server misconfiguration swaps it, and the
        // configured state never changes at runtime, so the swap is race-free.
        document.querySelectorAll('[data-meeting-controls-hint]').forEach((hint) => {
            hint.toggleAttribute('data-transcription-unavailable', unavailable);
            if (!active && !configured) {
                hint.textContent = configurationLabel;
            } else if (hint.dataset.textPeople) {
                hint.textContent = hint.dataset.textPeople;
            }
        });
    };

    const applyState = (data) => {
        if (!data || typeof data !== 'object') return;
        if (typeof data.asr_configured === 'boolean') configured = data.asr_configured;
        if (typeof data.room_active === 'boolean') roomActive = data.room_active;
        if (typeof data.active === 'boolean') {
            active = data.active;
            if (active) {
                // Ask citizens_list.js for the current microphone state — it only
                // broadcasts `wk:citizens-audio-mic` on changes, so without this
                // request a user already in the room would never start recording.
                // Idempotent: safe on every state message, including WS reconnects.
                document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic-sync'));
            }
        }
        applyButtonState();
        syncRecorder();
    };

    const fetchState = async () => {
        try {
            const response = await fetch(stateUrl, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {Accept: 'application/json'},
            });
            if (response.ok) applyState(await response.json());
        } catch (_) {
        }
    };

    const uploadSegment = async (wavBuffer, sessionId, seq, recordedAt) => {
        const params = new URLSearchParams({session_id: sessionId, seq: String(seq), ts: String(recordedAt)});
        const response = await fetch(`${segmentUrl}?${params.toString()}`, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'audio/wav',
                'X-CSRFToken': getCsrfToken(),
            },
            body: wavBuffer,
        });
        if (!response.ok) {
            console.warn('Transcription segment upload failed:', response.status);
            if (response.status === 409) {
                // Server says transcription is inactive — re-sync local state so
                // the recorder stops instead of wasting bandwidth on rejected audio.
                void fetchState();
            }
        }
    };

    const stopRecorder = () => {
        if (!recorder) return;
        // Upload the trailing partial segment — without this, speech shorter
        // than SEGMENT_MS (or the end of a session) would never be transcribed.
        flushSegment();
        window.clearInterval(recorder.timer);
        try {
            recorder.source.disconnect();
            recorder.processor.disconnect();
            recorder.muteGain.disconnect();
            recorder.context.close();
        } catch (_) {
        }
        recorder = null;
    };

    const flushSegment = () => {
        if (!recorder) return;
        const chunks = recorder.chunks;
        recorder.chunks = [];
        const samples = concatChunks(chunks);
        recorder.seq += 1;
        const recordedAt = recorder.segmentStartedAt / 1000;
        recorder.segmentStartedAt = Date.now();
        const seconds = samples.length / recorder.sampleRate;
        if (seconds < MIN_SEGMENT_SECONDS) return;
        const wav = encodeWav(samples, recorder.sampleRate);
        void uploadSegment(wav, recorder.sessionId, recorder.seq, recordedAt).catch(() => {});
    };

    const startRecorder = (track) => {
        stopRecorder();
        const sessionId = (window.crypto.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random()}`);
        let context;
        try {
            context = new AudioContext({sampleRate: PREFERRED_SAMPLE_RATE});
        } catch (_) {
            context = new AudioContext();
        }
        const source = context.createMediaStreamSource(new MediaStream([track]));
        const processor = context.createScriptProcessor(4096, 1, 1);
        processor.onaudioprocess = (event) => {
            const input = event.inputBuffer.getChannelData(0);
            recorder?.chunks.push(new Float32Array(input));
        };
        source.connect(processor);
        // ScriptProcessor only fires when connected to the destination; route it
        // through a muted gain node so the local microphone is never played back.
        const muteGain = context.createGain();
        muteGain.gain.value = 0;
        processor.connect(muteGain);
        muteGain.connect(context.destination);
        recorder = {
            context,
            source,
            processor,
            muteGain,
            track,
            chunks: [],
            seq: 0,
            sessionId,
            sampleRate: context.sampleRate,
            segmentStartedAt: Date.now(),
            timer: window.setInterval(flushSegment, SEGMENT_MS),
        };
        void context.resume().catch(() => {});
    };

    const syncRecorder = () => {
        const shouldRecord = active && micWanted && micTrack;
        if (shouldRecord && (!recorder || recorder.track !== micTrack)) {
            try {
                startRecorder(micTrack);
            } catch (error) {
                console.warn('Transcription recording unavailable:', error);
            }
        } else if (!shouldRecord) {
            stopRecorder();
        }
    };

    document.addEventListener('click', async (event) => {
        const button = event.target.closest('[data-transcription-toggle]');
        if (!button || button.disabled) return;
        button.disabled = true;
        try {
            const response = await fetch(toggleUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                },
                body: JSON.stringify({active: !active}),
            });
            if (response.ok) {
                applyState(await response.json());
            } else {
                applyButtonState();
            }
        } catch (_) {
            applyButtonState();
        }
    });

    document.addEventListener('wk:citizens-audio-mic', (event) => {
        const detail = event.detail || {};
        micTrack = detail.active && detail.track ? detail.track : null;
        micWanted = Boolean(detail.active);
        syncRecorder();
    });
    document.addEventListener('wk:citizens-audio-presence', (event) => {
        applyState(event.detail);
    });

    getSharedWebSocket().subscribeMessages((data) => {
        if (data && data.transcription_state) applyState(data.transcription_state);
        if (data && data.citizens_audio_room_state) applyState(data.citizens_audio_room_state);
    });
    document.addEventListener('wk:page-content-loaded', () => {
        applyButtonState();
    });
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && recorder) void recorder.context.resume().catch(() => {});
    });
    window.addEventListener('pagehide', () => {
        stopRecorder();
    });

    applyButtonState();
    void fetchState();
}

window.wkOnReady(initializeTranscription);
