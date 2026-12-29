/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'transcription.js');

function loadTranscription(getSharedWebSocket, tinyasr) {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8')
        .replace(/^import \{ getSharedWebSocket \} from '..\/..\/chat\/js\/websocket-manager\.js';\s*/m, '')
        .replace(/^import \* as tinyasr from '..\/..\/common\/js\/tinyasr\.js';\s*/m, '');
    new Function('getSharedWebSocket', 'tinyasr', source)(getSharedWebSocket, tinyasr);
}

function jsonResponse(data, ok = true) {
    return Promise.resolve({ok, json: () => Promise.resolve(data)});
}

function makeTinyAsr() {
    class FakeEngine {
        constructor(onMessage) {
            this.onMessage = onMessage;
            this.ready = false;
            this.start = jest.fn();
            this.push = jest.fn();
            this.stop = jest.fn(() => onMessage({
                type: 'finished',
                events: [{type: 'commit', words: [{text: 'Rozpoznany tekst'}]}],
            }));
            window.__tinyAsrEngine = this;
        }

        load() {
            this.ready = true;
            return Promise.resolve();
        }
    }
    return {
        tinyAsrSupported: () => true,
        TinyAsrEngine: FakeEngine,
        TINYASR_RESAMPLER_SOURCE: 'registerProcessor("fake", class {});',
        applyEvents: (events, state) => {
            for (const event of events || []) {
                if (event.type === 'commit') state.committedWords.push(...event.words);
                else if (event.type === 'replace') state.committedWords = event.words || [];
                else if (event.type === 'partial') state.partialWords = [...(event.open || []), ...(event.tail || [])];
            }
        },
        wordsText: (words) => (words || []).map((word, index) => `${index && !word.join ? ' ' : ''}${word.text || ''}`).join(''),
    };
}

class FakeNode {
    constructor() {
        this.port = {onmessage: null};
        this.gain = {value: 1};
    }
    connect() { return this; }
    disconnect() {}
}

class FakeAudioContext {
    constructor() {
        this.state = 'running';
        this.destination = {};
        this.audioWorklet = {addModule: jest.fn(() => Promise.resolve())};
    }
    createMediaStreamSource() { return new FakeNode(); }
    createGain() { return new FakeNode(); }
    resume() { return Promise.resolve(); }
    close() { return Promise.resolve(); }
}

class FakeAudioWorkletNode extends FakeNode {}

function flushPromises() {
    let pending = Promise.resolve();
    for (let i = 0; i < 8; i += 1) pending = pending.then(() => {});
    return pending;
}

describe('meeting local TinyASR transcription', () => {
    let messageHandler;
    let ws;
    let tinyasr;

    beforeEach(() => {
        jest.useFakeTimers();
        window.wkOnReady = (callback) => callback();
        delete window.wkTranscriptionInitialized;
        delete window.__tinyAsrEngine;
        window.isSecureContext = true;
        window.AudioContext = FakeAudioContext;
        window.AudioWorkletNode = FakeAudioWorkletNode;
        window.URL.createObjectURL = jest.fn(() => 'blob:worklet');
        window.URL.revokeObjectURL = jest.fn();
        global.AudioContext = FakeAudioContext;
        global.AudioWorkletNode = FakeAudioWorkletNode;
        global.MediaStream = class { constructor(tracks) { this.tracks = tracks; } };
        document.cookie = 'csrftoken=test-token';
        document.body.innerHTML = `
            <script id="meeting-transcription-script"
                    data-state-url="/meetings/api/transcription/"
                    data-toggle-url="/meetings/api/transcription/toggle/"
                    data-text-url="/meetings/api/transcription/text/"></script>
            <button id="global-transcription-toggle" data-transcription-toggle
                    class="tw-btn tw-btn-secondary tw-disabled"
                    data-label-on="Transcription on"
                    data-label-off="Transcription off"
                    data-label-unavailable-meeting="Needs two people"
                    data-label-unavailable-configuration="Unsupported browser"
                    aria-pressed="false" disabled>
                <i data-transcription-icon></i>
            </button>
            <p data-meeting-controls-hint data-text-people="Needs two people">Needs two people</p>
        `;
        messageHandler = null;
        ws = {
            subscribeMessages: (handler) => { messageHandler = handler; return () => {}; },
            subscribeConnection: () => () => {},
            isOpen: () => true,
            sendJson: jest.fn(),
        };
        window.fetch = jest.fn((url) => {
            if (String(url).includes('/toggle/')) {
                return jsonResponse({active: true, room_active: true, ready_account_count: 2, can_activate: true});
            }
            if (String(url).includes('/text/')) return jsonResponse({ok: true, chars: 16});
            return jsonResponse({active: false, room_active: true, ready_account_count: 2, can_activate: true});
        });
        tinyasr = makeTinyAsr();
    });

    afterEach(() => {
        jest.useRealTimers();
        jest.restoreAllMocks();
        delete global.AudioContext;
        delete global.AudioWorkletNode;
        delete global.MediaStream;
    });

    test('availability depends on local browser support and room quorum, not a server ASR key', async () => {
        loadTranscription(() => ws, tinyasr);
        await flushPromises();
        const button = document.getElementById('global-transcription-toggle');
        expect(button.disabled).toBe(false);
        expect(button.getAttribute('aria-pressed')).toBe('false');

        messageHandler({citizens_audio_room_state: {room_active: false, ready_account_count: 1}});
        expect(button.disabled).toBe(true);
        expect(button.getAttribute('title')).toBe('Needs two people');
    });

    test('microphone without floor does not create a recognizer', async () => {
        loadTranscription(() => ws, tinyasr);
        await flushPromises();
        messageHandler({transcription_state: {active: true}});
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic', {detail: {track: {kind: 'audio'}, active: false}}));
        expect(window.__tinyAsrEngine).toBeUndefined();
    });

    test('recognizes only the active local mic and posts plain text, never audio', async () => {
        loadTranscription(() => ws, tinyasr);
        await flushPromises();
        messageHandler({transcription_state: {active: true}});
        const localTrack = {kind: 'audio'};
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic', {detail: {track: localTrack, active: true}}));
        await flushPromises();
        expect(window.__tinyAsrEngine.start).toHaveBeenCalledTimes(1);

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic', {detail: {track: null, active: false}}));
        const textCall = window.fetch.mock.calls.find(([url]) => String(url).includes('/text/'));
        expect(textCall).toBeTruthy();
        expect(textCall[1].headers['Content-Type']).toBe('application/json');
        expect(textCall[1].headers['X-CSRFToken']).toBe('test-token');
        expect(JSON.parse(textCall[1].body).text).toBe('Rozpoznany tekst');
        expect(window.fetch.mock.calls.some(([, options]) => options?.headers?.['Content-Type'] === 'audio/wav')).toBe(false);
    });

    test('toggle click posts transcription state and applies the server response', async () => {
        loadTranscription(() => ws, tinyasr);
        await flushPromises();
        document.getElementById('global-transcription-toggle').click();
        await flushPromises();
        const toggleCall = window.fetch.mock.calls.find(([url]) => String(url).includes('/toggle/'));
        expect(toggleCall).toBeTruthy();
        expect(JSON.parse(toggleCall[1].body)).toEqual({active: true});
        expect(document.getElementById('global-transcription-toggle').getAttribute('aria-pressed')).toBe('true');
    });
});
