/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'transcription.js');

function loadTranscription(getSharedWebSocket) {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8')
        .replace(/^import \{ getSharedWebSocket \} from '\.\/websocket-manager\.js';\s*/m, '');
    new Function('getSharedWebSocket', source)(getSharedWebSocket);
}

function jsonResponse(data, ok = true) {
    return Promise.resolve({
        ok,
        json: () => Promise.resolve(data),
    });
}

describe('meeting transcription toggle', () => {
    let messageHandler;
    let ws;

    beforeEach(() => {
        jest.useFakeTimers();
        window.wkOnReady = (callback) => callback();
        document.cookie = 'csrftoken=test-token';
        document.body.innerHTML = `
            <button id="global-transcription-toggle" data-transcription-toggle
                    data-state-url="/chat/api/transcription/"
                    data-toggle-url="/chat/api/transcription/toggle/"
                    data-segment-url="/chat/api/transcription/segment/"
                    data-label-on="Transcription on"
                    data-label-off="Transcription off"
                    aria-pressed="false">
                <i data-transcription-icon></i>
            </button>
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
                return jsonResponse({active: true, asr_configured: true});
            }
            return jsonResponse({active: false, asr_configured: true});
        });
    });

    afterEach(() => {
        jest.useRealTimers();
        jest.restoreAllMocks();
    });

    test('applies inactive state from REST on load', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const button = document.getElementById('global-transcription-toggle');
        expect(button.getAttribute('aria-pressed')).toBe('false');
        expect(button.classList.contains('tw-transcription-active')).toBe(false);
        expect(button.querySelector('[data-transcription-icon]').classList.contains('tw-transcription-blink')).toBe(false);
    });

    test('websocket state message enables blinking indicator', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        messageHandler({transcription_state: {active: true, enabled_at: '2026-01-01T00:00:00'}});
        const button = document.getElementById('global-transcription-toggle');
        expect(button.getAttribute('aria-pressed')).toBe('true');
        expect(button.classList.contains('tw-transcription-active')).toBe(true);
        expect(button.querySelector('[data-transcription-icon]').classList.contains('tw-transcription-blink')).toBe(true);
        expect(button.getAttribute('title')).toBe('Transcription on');
    });

    test('click posts toggle and applies server state', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        document.getElementById('global-transcription-toggle').click();
        await Promise.resolve();
        await Promise.resolve();
        await Promise.resolve();
        const toggleCall = window.fetch.mock.calls.find(([url]) => String(url).includes('/toggle/'));
        expect(toggleCall).toBeTruthy();
        expect(JSON.parse(toggleCall[1].body)).toEqual({active: true});
        const button = document.getElementById('global-transcription-toggle');
        expect(button.getAttribute('aria-pressed')).toBe('true');
    });

    test('mic event without audio context does not start recording', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        messageHandler({transcription_state: {active: true}});
        const fakeTrack = {kind: 'audio'};
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic', {detail: {track: fakeTrack, active: true}}));
        // jsdom has no AudioContext — recorder must fail silently, not throw
        expect(document.getElementById('global-transcription-toggle').getAttribute('aria-pressed')).toBe('true');
    });
});
