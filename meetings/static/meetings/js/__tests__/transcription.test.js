/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'transcription.js');

function loadTranscription(getSharedWebSocket) {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8')
        .replace(/^import \{ getSharedWebSocket \} from '..\/..\/chat\/js\/websocket-manager\.js';\s*/m, '');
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
        delete window.wkTranscriptionInitialized;
        document.cookie = 'csrftoken=test-token';
        document.body.innerHTML = `
            <script id="meeting-transcription-script"
                    data-state-url="/meetings/api/transcription/"
                    data-toggle-url="/meetings/api/transcription/toggle/"
                    data-segment-url="/meetings/api/transcription/segment/"></script>
            <button id="global-transcription-toggle" data-transcription-toggle
                    class="tw-btn tw-btn-secondary tw-disabled"
                    data-label-on="Transcription on"
                    data-label-off="Transcription off"
                    data-label-unavailable-meeting="Needs two people"
                    data-label-unavailable-configuration="Transcription unavailable"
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
                return jsonResponse({active: true, asr_configured: true, room_active: true, ready_account_count: 2, can_activate: true});
            }
            return jsonResponse({active: false, asr_configured: true, room_active: true, ready_account_count: 2, can_activate: true});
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
        expect(button.disabled).toBe(false);
        expect(button.classList.contains('tw-btn-primary')).toBe(true);
        expect(button.classList.contains('tw-btn-secondary')).toBe(false);
        expect(button.classList.contains('tw-disabled')).toBe(false);
        expect(button.classList.contains('tw-transcription-active')).toBe(false);
        expect(button.querySelector('[data-transcription-icon]').classList.contains('tw-transcription-blink')).toBe(false);
    });

    test('unavailable explanation goes to the hint element, not the button', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const hint = document.querySelector('[data-meeting-controls-hint]');
        // Room active and configured — no flag, static people text stays in place.
        expect(hint.hasAttribute('data-transcription-unavailable')).toBe(false);
        expect(hint.textContent).toBe('Needs two people');

        messageHandler({transcription_state: {active: false, room_active: false}});
        expect(hint.hasAttribute('data-transcription-unavailable')).toBe(true);
        expect(hint.textContent).toBe('Needs two people');

        messageHandler({transcription_state: {active: false, room_active: true}});
        expect(hint.hasAttribute('data-transcription-unavailable')).toBe(false);
    });

    test('unconfigured transcription explains configuration in the hint', async () => {
        window.fetch = jest.fn(() => jsonResponse({active: false, asr_configured: false, room_active: true, ready_account_count: 2, can_activate: false}));
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const hint = document.querySelector('[data-meeting-controls-hint]');
        expect(hint.hasAttribute('data-transcription-unavailable')).toBe(true);
        expect(hint.textContent).toBe('Transcription unavailable');
    });

    test('websocket state message enables blinking indicator', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        messageHandler({transcription_state: {active: true, enabled_at: '2026-01-01T00:00:00'}});
        const button = document.getElementById('global-transcription-toggle');
        expect(button.getAttribute('aria-pressed')).toBe('true');
        expect(button.disabled).toBe(false);
        expect(button.classList.contains('tw-btn-success')).toBe(true);
        expect(button.classList.contains('tw-btn-primary')).toBe(false);
        expect(button.classList.contains('tw-btn-secondary')).toBe(false);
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

    test('inactive transcription is unavailable without room quorum', async () => {
        window.fetch = jest.fn(() => jsonResponse({active: false, asr_configured: true, room_active: false, ready_account_count: 1, can_activate: false}));
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const button = document.getElementById('global-transcription-toggle');
        expect(button.disabled).toBe(true);
        expect(button.classList.contains('tw-btn-secondary')).toBe(true);
        expect(button.classList.contains('tw-disabled')).toBe(true);
        expect(button.classList.contains('tw-btn-primary')).toBe(false);
        expect(button.getAttribute('title')).toBe('Needs two people');
    });

    test('room state websocket message updates availability', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const button = document.getElementById('global-transcription-toggle');
        expect(button.disabled).toBe(false);

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [], microphoneStates: {}, qualities: {}, room_active: false, ready_account_count: 1},
        }));
        expect(button.disabled).toBe(true);
        expect(button.classList.contains('tw-btn-secondary')).toBe(true);
        expect(button.classList.contains('tw-disabled')).toBe(true);

        messageHandler({citizens_audio_room_state: {room_active: true, ready_account_count: 2}});
        expect(button.disabled).toBe(false);
        expect(button.classList.contains('tw-btn-primary')).toBe(true);
        expect(button.classList.contains('tw-disabled')).toBe(false);
    });

    test('active transcription remains enabled after quorum is lost', async () => {
        loadTranscription(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        messageHandler({transcription_state: {active: true, enabled_at: '2026-01-01T00:00:00'}});
        messageHandler({citizens_audio_room_state: {room_active: false, ready_account_count: 1}});
        const button = document.getElementById('global-transcription-toggle');
        expect(button.disabled).toBe(false);
        expect(button.classList.contains('tw-btn-success')).toBe(true);
        expect(button.querySelector('[data-transcription-icon]').classList.contains('tw-transcription-blink')).toBe(true);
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
