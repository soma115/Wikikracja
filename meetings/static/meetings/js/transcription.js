/**
 * @file
 * Meeting transcription: global on/off toggle plus on-device recognition.
 * TinyASR processes only the local participant's microphone while that
 * participant holds the floor. The server receives only finished text and
 * verifies floor ownership before writing the daily transcript document.
 * Normal LiveKit audio publication remains unchanged; no second audio upload
 * is made for transcription.
 */
import { getSharedWebSocket } from '../../chat/js/websocket-manager.js';
import * as tinyasr from '../../common/js/tinyasr.js';

const SEGMENT_MS = 30000;
const MAX_TEXT_CHARS = 4000;

function getCsrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
}

function initializeTranscription() {
    const configScript = document.getElementById('meeting-transcription-script');
    if (!configScript || window.wkTranscriptionInitialized) return;
    window.wkTranscriptionInitialized = true;

    const stateUrl = configScript.dataset.stateUrl;
    const toggleUrl = configScript.dataset.toggleUrl;
    const textUrl = configScript.dataset.textUrl;
    let active = false;
    let configured = tinyasr.tinyAsrSupported();
    let roomActive = false;
    let micTrack = null;
    let micWanted = false;
    let recognizer = null;
    let engine = null;
    let statePollTimer = 0;
    const asrState = {committedWords: [], partialWords: []};
    const pendingSegments = [];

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
        document.querySelectorAll('[data-meeting-controls-hint]').forEach((hint) => {
            hint.toggleAttribute('data-transcription-unavailable', unavailable);
            if (!configured) hint.textContent = configurationLabel;
            else if (hint.dataset.textPeople) hint.textContent = hint.dataset.textPeople;
        });
    };

    const applyState = (data) => {
        if (!data || typeof data !== 'object') return;
        if (typeof data.room_active === 'boolean') roomActive = data.room_active;
        if (typeof data.active === 'boolean') {
            active = data.active;
            if (active) {
                document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic-sync'));
                if (!statePollTimer) statePollTimer = window.setInterval(fetchState, 30000);
            } else if (statePollTimer) {
                window.clearInterval(statePollTimer);
                statePollTimer = 0;
            }
        }
        applyButtonState();
        syncRecognizer();
    };

    const fetchState = async () => {
        try {
            const response = await fetch(stateUrl, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {Accept: 'application/json'},
            });
            if (response.ok) applyState(await response.json());
        } catch (_) {}
    };

    const uploadText = (text, startedAt) => {
        const body = {text: text.slice(0, MAX_TEXT_CHARS)};
        if (startedAt) body.ts = startedAt / 1000;
        fetch(textUrl, {
            method: 'POST',
            credentials: 'same-origin',
            keepalive: true,
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken(),
            },
            body: JSON.stringify(body),
        }).then((response) => {
            if (!response.ok) {
                console.warn('Transcription text upload failed:', response.status);
                if (response.status === 409) void fetchState();
            }
        }).catch(() => {});
    };

    const handleEngineMessage = (data) => {
        if (!data || typeof data !== 'object') return;
        if (data.type === 'events') {
            tinyasr.applyEvents(data.events, asrState);
        } else if (data.type === 'finished') {
            tinyasr.applyEvents(data.events, asrState);
            const text = tinyasr.wordsText([...asrState.committedWords, ...asrState.partialWords]).trim();
            asrState.committedWords = [];
            asrState.partialWords = [];
            const segment = pendingSegments.shift();
            if (text) uploadText(text, segment?.startedAt);
        } else if (data.type === 'error') {
            console.warn('Meeting transcription engine error:', data.message);
            stopRecognizer();
        }
    };

    const handleEngineError = () => {
        console.warn('Meeting transcription worker failed.');
        stopRecognizer();
    };

    const getEngine = () => {
        if (!engine) engine = new tinyasr.TinyAsrEngine(handleEngineMessage, handleEngineError);
        return engine;
    };

    const postStop = (eng, startedAt) => {
        if (!eng.ready) return;
        pendingSegments.push({startedAt});
        eng.stop();
    };

    const teardownAudio = (rec) => {
        window.clearInterval(rec.timer);
        try {
            rec.source?.disconnect();
            rec.processor?.disconnect();
            rec.mute?.disconnect();
        } catch (_) {}
        if (rec.context) rec.context.close().catch(() => {});
    };

    const rotateSegment = (rec) => {
        if (recognizer !== rec) return;
        const eng = getEngine();
        const startedAt = rec.segmentStartedAt;
        rec.segmentStartedAt = Date.now();
        // Worker messages are FIFO: finish the current utterance, then start
        // its successor without allowing the sessions' word events to mix.
        postStop(eng, startedAt);
        eng.start();
        rec.sessionStarted = true;
    };

    const startRecognizer = async (track) => {
        const eng = getEngine();
        const rec = {
            track,
            context: null,
            source: null,
            processor: null,
            mute: null,
            timer: 0,
            segmentStartedAt: Date.now(),
            pendingChunks: [],
            sessionStarted: false,
        };
        recognizer = rec;
        try {
            // Capture only the local floor-holder's track immediately. PCM
            // chunks stay in memory while the model downloads, so first-use
            // latency does not discard the start of a floor turn.
            const context = new AudioContext();
            const workletUrl = URL.createObjectURL(new Blob([tinyasr.TINYASR_RESAMPLER_SOURCE], {type: 'text/javascript'}));
            try {
                await context.audioWorklet.addModule(workletUrl);
            } finally {
                URL.revokeObjectURL(workletUrl);
            }
            if (recognizer !== rec) {
                await context.close().catch(() => {});
                return;
            }
            const source = context.createMediaStreamSource(new MediaStream([track]));
            const processor = new AudioWorkletNode(context, 'wk-tinyasr-resampler');
            const mute = context.createGain();
            mute.gain.value = 0;
            processor.port.onmessage = (event) => {
                if (recognizer !== rec) return;
                const chunk = event.data;
                if (!chunk?.length) return;
                if (rec.sessionStarted) eng.push(chunk);
                else rec.pendingChunks.push(chunk);
            };
            source.connect(processor).connect(mute).connect(context.destination);
            Object.assign(rec, {context, source, processor, mute});
            if (context.state === 'suspended') await context.resume();
            if (recognizer !== rec) {
                teardownAudio(rec);
                return;
            }
            rec.segmentStartedAt = Date.now();
            await eng.load();
            if (recognizer !== rec) {
                teardownAudio(rec);
                return;
            }
            eng.start();
            rec.sessionStarted = true;
            rec.pendingChunks.forEach((chunk) => eng.push(chunk));
            rec.pendingChunks = [];
            rec.timer = window.setInterval(() => rotateSegment(rec), SEGMENT_MS);
        } catch (error) {
            console.warn('Meeting transcription unavailable:', error);
            teardownAudio(rec);
            if (recognizer === rec) recognizer = null;
        }
    };

    const stopRecognizer = () => {
        const rec = recognizer;
        if (!rec) return;
        recognizer = null;
        teardownAudio(rec);
        rec.sessionStarted = false;
        rec.pendingChunks = [];
        // Flush trailing speech on floor loss, mute, or transcription shutdown.
        postStop(getEngine(), rec.segmentStartedAt);
    };

    function syncRecognizer() {
        const shouldRun = active && micWanted && micTrack && configured;
        if (shouldRun && (!recognizer || recognizer.track !== micTrack)) {
            stopRecognizer();
            void startRecognizer(micTrack);
        } else if (!shouldRun && recognizer) {
            stopRecognizer();
        }
    }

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
            if (response.ok) applyState(await response.json());
            else applyButtonState();
        } catch (_) {
            applyButtonState();
        }
    });

    document.addEventListener('wk:citizens-audio-mic', (event) => {
        const detail = event.detail || {};
        micTrack = detail.active && detail.track ? detail.track : null;
        micWanted = Boolean(detail.active);
        syncRecognizer();
    });
    document.addEventListener('wk:citizens-audio-presence', (event) => applyState(event.detail));

    getSharedWebSocket().subscribeMessages((data) => {
        if (data && data.transcription_state) applyState(data.transcription_state);
        if (data && data.citizens_audio_room_state) applyState(data.citizens_audio_room_state);
    });
    document.addEventListener('wk:page-content-loaded', applyButtonState);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && recognizer?.context) void recognizer.context.resume().catch(() => {});
    });
    window.addEventListener('pagehide', stopRecognizer);

    applyButtonState();
    void fetchState();
}

window.wkOnReady(initializeTranscription);
