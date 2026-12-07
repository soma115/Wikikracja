/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'citizens_list.js');
const PRESENCE_SCRIPT_PATH = path.join(__dirname, '..', '..', '..', '..', '..', 'chat', 'static', 'chat', 'js', 'presence.js');

function loadCitizensList() {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(source)();
}

function loadPresenceScript(getSharedWebSocket) {
    const source = fs.readFileSync(PRESENCE_SCRIPT_PATH, 'utf8').replace(/^import \{ getSharedWebSocket \} from '\.\/websocket-manager\.js';\s*/m, '');
    new Function('getSharedWebSocket', source)(getSharedWebSocket);
}

describe('citizens list presence refresh', () => {
    beforeEach(() => {
        jest.useFakeTimers();
        window.history.replaceState({}, '', '/obywatele/?aktywnosc=online');
        window.wkOnReady = callback => callback();
        window.debounce = callback => callback;
        window.PagePrefs = {applyView: jest.fn(), write: jest.fn()};
        window.sessionStorage.clear();
        window.localStorage.clear();
        document.body.innerHTML = `
            <input id="citizens-search" value="">
            <div data-view-container>
                <div id="citizens-list-view"><div class="tw-user-row" data-user-id="1" data-search="Old user"></div></div>
                <div id="citizens-grid-view"><div class="tw-citizen-card" data-user-id="1" data-search="Old user"></div></div>
            </div>
        `;
    });

    afterEach(() => {
        jest.clearAllTimers();
        jest.useRealTimers();
        jest.restoreAllMocks();
        delete window.LivekitClient;
        delete window.apiFetch;
        delete window.wkCitizensListControllerInitialized;
        delete window.wkCitizensAudioRoomInitialized;
    });

    test('refreshes both views after a presence update without reloading the page', async () => {
        const responseHtml = `
            <div data-view-container>
                <div id="citizens-list-view"><div class="tw-user-row" data-user-id="2" data-search="New user"></div></div>
                <div id="citizens-grid-view"><div class="tw-citizen-card" data-user-id="2" data-search="New user"></div></div>
            </div>
        `;
        const fetchMock = jest.fn().mockResolvedValue({ok: true, text: async () => responseHtml});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        loadCitizensList();

        document.dispatchEvent(new CustomEvent('wk:presence-update', {detail: {user_id: 2}}));
        jest.advanceTimersByTime(250);
        await Promise.resolve();
        await Promise.resolve();

        expect(fetchMock).toHaveBeenCalledWith(
            expect.objectContaining({search: '?aktywnosc=online&partial=1'}),
            expect.objectContaining({credentials: 'same-origin'}),
        );
        expect(document.querySelector('#citizens-list-view [data-user-id="2"]')).not.toBeNull();
        expect(document.querySelector('#citizens-grid-view [data-user-id="2"]')).not.toBeNull();
        expect(window.PagePrefs.applyView).toHaveBeenCalledWith('list');
    });

    test('joins the voice room automatically, enables the microphone and pulses while another person is present', async () => {
        const ownPresenceKey = 'b'.repeat(32);
        const remotePresenceKey = 'a'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-sdk-url="https://cdn.example.test/livekit.js"
                data-label-on="Microphone on"
                data-label-off="Microphone off"
                aria-pressed="false" disabled>
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
            <section id="citizens-audio-chat"
                >
                <h2>Group conversation</h2>
                <button id="citizens-audio-mute" data-citizens-audio-mute aria-pressed="false" disabled>
                    <span data-microphone-label>Microphone off</span>
                </button>
                <span data-voice-listener-key="${remotePresenceKey}" class="tw-d-none"></span>
                <span data-voice-listener-key="${ownPresenceKey}" class="tw-d-none"></span>
                <div id="citizens-list-view"></div>
            </section>
            <div id="citizens-audio-tracks"></div>
        `;

        const handlers = {};
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                mockRoom = this;
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
            connect = jest.fn().mockResolvedValue(undefined);
            disconnect = jest.fn();
        }
        const roomEvent = {
            TrackSubscribed: 'trackSubscribed',
            TrackUnsubscribed: 'trackUnsubscribed',
            ParticipantConnected: 'participantConnected',
            ParticipantDisconnected: 'participantDisconnected',
            Disconnected: 'disconnected',
        };
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: false})
            .mockResolvedValue({
                ok: true,
                json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: ownPresenceKey, muted: false, preference_configured: true}),
            });
        window.localStorage.setItem('wikikracja:citizens-audio:muted:anonymous', 'true');
        let mockRoom;
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((_url, {body}) => Promise.resolve({ok: true, json: async () => ({muted: body.muted, preference_configured: true})}));
        window.LivekitClient = {Room: MockRoom, RoomEvent: roomEvent};

        loadCitizensList();
        for (let index = 0; index < 5; index++) await Promise.resolve();
        expect(fetchMock).toHaveBeenCalledTimes(1);
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        const room = mockRoom;
        const muteButton = document.getElementById('citizens-audio-mute');
        const globalMuteButton = document.getElementById('global-citizens-audio-mute');
        expect(document.querySelector('#citizens-audio-chat h2').textContent).toBe('Group conversation');
        expect(fetchMock).toHaveBeenCalledTimes(2);
        expect(fetchMock).toHaveBeenLastCalledWith('/obywatele/audio/token/', expect.objectContaining({cache: 'no-store'}));
        expect(room.connect).toHaveBeenCalledWith('wss://voice.example.test', 'signed-token');
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(true);
        expect(muteButton.disabled).toBe(false);
        expect(muteButton.querySelector('[data-microphone-label]').textContent).toBe('Microphone on');
        expect(muteButton.getAttribute('aria-pressed')).toBe('true');
        expect(muteButton.classList.contains('tw-btn-success')).toBe(true);
        expect(globalMuteButton.getAttribute('aria-label')).toBe('Microphone on');
        expect(globalMuteButton.getAttribute('aria-pressed')).toBe('true');
        expect(globalMuteButton.querySelector('[data-microphone-on]').classList.contains('tw-d-none')).toBe(false);
        expect(document.getElementById('citizens-audio-unlock')).toBeNull();
        expect(document.getElementById('citizens-audio-retry')).toBeNull();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: true}));
        await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        expect(muteButton.getAttribute('aria-pressed')).toBe('false');
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
        expect(muteButton.getAttribute('aria-pressed')).toBe('true');

        room.remoteParticipants.set('another-person', {identity: `citizens-audio-${remotePresenceKey}-random-id`});
        handlers[roomEvent.ParticipantConnected]();
        expect(muteButton.classList.contains('tw-animate-pulse')).toBe(true);
        expect(document.querySelector(`[data-voice-listener-key="${remotePresenceKey}"]`).classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelector(`[data-voice-listener-key="${ownPresenceKey}"]`).classList.contains('tw-d-none')).toBe(true);

        const refreshedMarker = document.createElement('span');
        refreshedMarker.dataset.voiceListenerKey = remotePresenceKey;
        refreshedMarker.classList.add('tw-d-none');
        document.querySelector('#citizens-list-view').appendChild(refreshedMarker);
        document.dispatchEvent(new CustomEvent('wk:citizens-list-refreshed'));
        expect(refreshedMarker.classList.contains('tw-d-none')).toBe(false);
        room.remoteParticipants.delete('another-person');
        handlers[roomEvent.ParticipantDisconnected]();
        expect(document.querySelector(`[data-voice-listener-key="${remotePresenceKey}"]`).classList.contains('tw-d-none')).toBe(true);
        expect(muteButton.classList.contains('tw-animate-pulse')).toBe(false);

        const audio = document.createElement('audio');
        audio.play = jest.fn().mockResolvedValue(undefined);
        handlers[roomEvent.TrackSubscribed](
            {kind: 'audio', attach: () => audio},
            {},
            {identity: `citizens-audio-${remotePresenceKey}-remote-session`},
        );
        expect(audio.play).toHaveBeenCalledTimes(1);
        const ownAudio = document.createElement('audio');
        const ownTrack = {kind: 'audio', attach: jest.fn(() => ownAudio)};
        handlers[roomEvent.TrackSubscribed](
            ownTrack,
            {},
            {identity: `citizens-audio-${ownPresenceKey}-another-tab`},
        );
        expect(ownTrack.attach).not.toHaveBeenCalled();
        expect(document.getElementById('citizens-audio-tracks').contains(ownAudio)).toBe(false);
        await jest.advanceTimersByTimeAsync(5000);
        expect(audio.play).toHaveBeenCalledTimes(2);

        muteButton.click();
        for (let index = 0; index < 3; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        expect(muteButton.querySelector('[data-microphone-label]').textContent).toBe('Microphone off');
        expect(muteButton.getAttribute('aria-pressed')).toBe('false');
        expect(muteButton.classList.contains('tw-btn-danger')).toBe(true);
        expect(globalMuteButton.getAttribute('aria-label')).toBe('Microphone off');
        expect(globalMuteButton.getAttribute('aria-pressed')).toBe('false');
        expect(window.localStorage.getItem('wikikracja:citizens-audio:muted:anonymous')).toBe('true');

        room.state = 'disconnected';
        handlers[roomEvent.Disconnected]();
        expect(muteButton.disabled).toBe(true);
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(fetchMock).toHaveBeenCalledTimes(3);
        expect(mockRoom.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);

        const connectedRoom = mockRoom;
        const navigationButton = document.createElement('button');
        navigationButton.dataset.citizensAudioMute = '';
        navigationButton.disabled = true;
        navigationButton.innerHTML = '<i data-microphone-on></i><i data-microphone-off></i>';
        document.body.appendChild(navigationButton);
        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
        expect(navigationButton.disabled).toBe(false);
        expect(navigationButton.getAttribute('aria-pressed')).toBe('true');

        loadCitizensList();
        expect(mockRoom).toBe(connectedRoom);
        expect(fetchMock).toHaveBeenCalledTimes(3);
        navigationButton.click();
        for (let index = 0; index < 3; index++) await Promise.resolve();
        expect(connectedRoom.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
    });

    test('starts muted when there is no saved microphone preference', async () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on"
                data-label-off="Microphone off"
                disabled>
                <i data-microphone-on></i><i data-microphone-off></i>
            </button>
            <div id="citizens-audio-tracks"></div>
        `;

        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                room = this;
            }
            on() { return this; }
            connect = jest.fn().mockResolvedValue(undefined);
        }
        const fetchMock = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: 'a'.repeat(32), muted: true, preference_configured: false}),
        });
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        for (let index = 0; index < 8; index++) await Promise.resolve();
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(false);
        expect(window.apiFetch).toBeUndefined();
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('false');
    });

    test('migrates the existing localStorage microphone preference when the server preference is unset', async () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on"
                data-label-off="Microphone off"
                disabled>
                <i data-microphone-on></i><i data-microphone-off></i>
            </button>
            <div id="citizens-audio-tracks"></div>
        `;
        window.localStorage.setItem('wikikracja:citizens-audio:muted:anonymous', 'false');

        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                room = this;
            }
            on() { return this; }
            connect = jest.fn().mockResolvedValue(undefined);
        }
        const fetchMock = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: 'a'.repeat(32), muted: true, preference_configured: false}),
        });
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((_url, {body}) => Promise.resolve({ok: true, json: async () => ({muted: body.muted, preference_configured: true})}));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/preference/', {
            method: 'POST',
            body: {muted: false, initialize: true},
        });
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(true);
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('true');
        expect(document.getElementById('global-citizens-audio-mute').classList.contains('tw-btn-success')).toBe(true);
    });

    test('shows the sidebar speaker icon when the global presence endpoint finds another participant', async () => {
        document.body.innerHTML = `
            <a data-audio-presence-url="/obywatele/audio/presence/">
                <span id="citizens-audio-sidebar-indicator" class="tw-d-none"></span>
            </a>
        `;
        const websocket = {
            isOpen: () => false,
            sendJson: jest.fn(),
            subscribeMessages: jest.fn(),
            subscribeConnection: jest.fn(),
        };
        const getSharedWebSocket = jest.fn(() => websocket);
        const fetchMock = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({present: true}),
        });
        window.fetch = fetchMock;
        global.fetch = fetchMock;

        loadPresenceScript(getSharedWebSocket);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(fetchMock).toHaveBeenCalledWith('/obywatele/audio/presence/', expect.objectContaining({cache: 'no-store'}));
        expect(document.getElementById('citizens-audio-sidebar-indicator').classList.contains('tw-d-none')).toBe(false);
        expect(getSharedWebSocket).toHaveBeenCalledTimes(1);
    });
});
