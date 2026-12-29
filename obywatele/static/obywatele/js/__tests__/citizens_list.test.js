/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'citizens_list.js');
const HELPERS_SCRIPT_PATH = path.join(__dirname, '..', 'citizens_list_helpers.js');
const PRESENCE_SCRIPT_PATH = path.join(__dirname, '..', '..', '..', '..', '..', 'chat', 'static', 'chat', 'js', 'presence.js');

function loadCitizensListHelpers() {
    const source = fs.readFileSync(HELPERS_SCRIPT_PATH, 'utf8');
    new Function(source)();
}

function loadCitizensList() {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(source)();
}

function loadPresenceScript(getSharedWebSocket) {
    const source = fs.readFileSync(PRESENCE_SCRIPT_PATH, 'utf8').replace(/^import \{ getSharedWebSocket \} from '\.\/websocket-manager\.js';\s*/m, '');
    new Function('getSharedWebSocket', source)(getSharedWebSocket);
}

describe('citizens list presence refresh', () => {
    let originalDocumentAddEventListener;
    let originalWindowAddEventListener;
    let documentListeners = [];
    let windowListeners = [];

    beforeEach(() => {
        documentListeners = [];
        windowListeners = [];
        originalDocumentAddEventListener = document.addEventListener;
        originalWindowAddEventListener = window.addEventListener;
        document.addEventListener = function (type, listener, options) {
            documentListeners.push([type, listener, options]);
            return originalDocumentAddEventListener.call(this, type, listener, options);
        };
        window.addEventListener = function (type, listener, options) {
            windowListeners.push([type, listener, options]);
            return originalWindowAddEventListener.call(this, type, listener, options);
        };
        Object.defineProperty(document, 'hidden', {configurable: true, value: false});
        jest.useFakeTimers();
        window.history.replaceState({}, '', '/obywatele/?aktywnosc=online');
        window.wkOnReady = callback => callback();
        window.debounce = callback => callback;
        window.PagePrefs = {applyView: jest.fn(), write: jest.fn()};
        loadCitizensListHelpers();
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
        documentListeners.forEach(([type, listener, options]) => document.removeEventListener(type, listener, options));
        windowListeners.forEach(([type, listener, options]) => window.removeEventListener(type, listener, options));
        document.addEventListener = originalDocumentAddEventListener;
        window.addEventListener = originalWindowAddEventListener;
        jest.clearAllTimers();
        jest.useRealTimers();
        jest.restoreAllMocks();
        delete window.LivekitClient;
        delete window.apiFetch;
        delete window.wkCitizensListControllerInitialized;
        delete window.wkCitizensListHelpers;
        delete window.wkCitizensAudioRoomInitialized;
        delete window.wkCitizensAudioPresenceKeys;
        delete window.wkCitizensAudioMicrophoneStates;
        delete window.wkCitizensAudioQualities;
        delete window.performance.getEntriesByType;
        delete window.navigator.mediaDevices;
        delete window.navigator.wakeLock;
        delete window.showToast;
        Object.defineProperty(document, 'hidden', {configurable: true, value: false});
        document.getElementById('citizens-audio-tracks')?.remove();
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

    test('filters both citizen views with a trimmed case-insensitive query', () => {
        document.body.innerHTML = `
            <input id="citizens-search" value="  aLiCe  ">
            <span id="citizens-count"></span>
            <div data-view-container>
                <div id="citizens-list-view">
                    <div class="tw-user-row" data-search="Alice Example"></div>
                    <div class="tw-user-row" data-search="Bob Example"></div>
                </div>
                <div id="citizens-grid-view">
                    <div class="tw-citizen-card" data-search="Alice Example"></div>
                    <div class="tw-citizen-card" data-search="Bob Example"></div>
                </div>
            </div>
        `;
        loadCitizensList();

        document.getElementById('citizens-search').dispatchEvent(new Event('input'));

        expect(document.querySelector('#citizens-list-view .tw-user-row').classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelectorAll('#citizens-list-view .tw-user-row.tw-d-none')).toHaveLength(1);
        expect(document.querySelector('#citizens-grid-view .tw-citizen-card').classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelectorAll('#citizens-grid-view .tw-citizen-card.tw-d-none')).toHaveLength(1);
        expect(document.getElementById('citizens-count').textContent).toBe('1');
    });

    test('joins on request, enables the microphone and leaves every device on request', async () => {
        const ownPresenceKey = 'b'.repeat(32);
        const remotePresenceKey = 'a'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                data-join-label="Join group conversation"
                data-leave-label="Leave group conversation on all devices"
                data-quality-label-excellent="Very good connection"
                data-quality-label-good="Good connection"
                data-quality-label-degraded="Connection quality degraded"
                data-quality-label-poor="Poor connection"
                data-quality-label-lost="Connection lost"
                data-quality-label-unknown="Connection quality unknown"
                data-quality-loss-label="Incoming audio packet loss"
                aria-pressed="false">
                <i data-audio-room-on class="fas fa-volume-high tw-d-none"></i>
                <i data-audio-room-off class="fas fa-volume-xmark tw-text-danger"></i>
            </button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-sdk-url="https://cdn.example.test/livekit.js"
                data-label-on="Microphone on"
                data-label-off="Microphone off"
                aria-pressed="false">
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
            <span data-voice-listener-key="${remotePresenceKey}" class="tw-d-none"></span>
            <span data-voice-listener-key="${ownPresenceKey}" class="tw-d-none"></span>
            <div id="citizens-list-view">
                <span data-voice-quality-key="${remotePresenceKey}" class="tw-d-none">
                    <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
                </span>
            </div>
            <div id="citizens-grid-view">
                <span data-voice-quality-key="${remotePresenceKey}" class="tw-d-none">
                    <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
                </span>
            </div>
            <div id="citizens-audio-tracks"></div>
        `;

        const handlers = {};
        class MockRoom {
            constructor(options) {
                this.options = options;
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {connectionQuality: 'excellent', setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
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
            ConnectionQualityChanged: 'connectionQualityChanged',
        };
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValueOnce({ok: false, status: 409})
            .mockResolvedValueOnce({
                ok: true,
                json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: ownPresenceKey, muted: true, preference_configured: true, disconnect_generation: 0, capture_options: {noiseSuppression: false, voiceIsolation: 'not-a-boolean', channelCount: 'not-a-number'}}),
            })
            .mockResolvedValue({
                ok: true,
                json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: ownPresenceKey, muted: true, preference_configured: true, disconnect_generation: 0, capture_options: {noiseSuppression: false, voiceIsolation: 'not-a-boolean', channelCount: 2}}),
            });
        window.localStorage.setItem('wikikracja:citizens-audio:muted:anonymous', 'true');
        window.wkCitizensAudioPresenceKeys = [remotePresenceKey];
        let mockRoom;
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: true, ready_account_count: 2}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
        window.LivekitClient = {Room: MockRoom, RoomEvent: roomEvent};

        loadCitizensList();
        for (let index = 0; index < 5; index++) await Promise.resolve();
        expect(fetchMock).not.toHaveBeenCalled();
        expect(document.getElementById('global-citizens-audio-mute').disabled).toBe(false);
        expect(document.querySelector('[data-audio-room-off]').classList.contains('tw-d-none')).toBe(false);
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        expect(fetchMock).toHaveBeenCalledTimes(2);
        expect(document.querySelector('[data-audio-room-off]').classList.contains('tw-d-none')).toBe(true);
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        const room = mockRoom;
        const globalMuteButton = document.getElementById('global-citizens-audio-mute');
        const qualityMarkers = document.querySelectorAll(`[data-voice-quality-key="${remotePresenceKey}"]`);
        qualityMarkers.forEach((marker) => {
            expect(marker.classList.contains('tw-d-none')).toBe(false);
            expect(marker.getAttribute('aria-label')).toBe('Connection quality unknown');
            expect(marker.querySelectorAll('.tw-voice-bar')).toHaveLength(4);
            expect(marker.querySelectorAll('.tw-voice-bar-on')).toHaveLength(0);
        });
        expect(document.querySelector('[data-audio-room-on]').classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelector('[data-audio-room-off]').classList.contains('tw-d-none')).toBe(true);
        expect(document.getElementById('citizens-audio-chat')).toBeNull();
        expect(fetchMock).toHaveBeenCalledTimes(3);
        expect(fetchMock.mock.calls.at(-1)[0].toString()).toContain('/obywatele/audio/token/?session_id=');
        expect(fetchMock).toHaveBeenLastCalledWith(expect.any(URL), expect.objectContaining({cache: 'no-store'}));
        expect(window.apiFetch.mock.calls.filter(([url]) => url.endsWith('/session/'))).toHaveLength(2);
        expect(document.getElementById('global-citizens-audio-join').disabled).toBe(false);
        expect(room.connect).toHaveBeenCalledWith('wss://voice.example.test', 'signed-token');
        expect(room.options.audioCaptureDefaults).toEqual({
            echoCancellation: true,
            noiseSuppression: false,
            voiceIsolation: true,
            autoGainControl: true,
            channelCount: 1,
            googEchoCancellation: true,
            googNoiseSuppression: true,
            googHighpassFilter: true,
            googNoiseSuppression2: true,
            googDAEchoCancellation: true,
        });
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        expect(globalMuteButton.getAttribute('aria-label')).toBe('Microphone off');
        expect(globalMuteButton.getAttribute('aria-pressed')).toBe('false');
        expect(globalMuteButton.classList.contains('tw-btn-primary')).toBe(true);
        expect(globalMuteButton.querySelector('[data-microphone-on]').classList.contains('tw-d-none')).toBe(true);
        expect(document.getElementById('citizens-audio-unlock')).toBeNull();
        expect(document.getElementById('citizens-audio-retry')).toBeNull();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: true}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        expect(globalMuteButton.getAttribute('aria-pressed')).toBe('false');
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
        expect(globalMuteButton.getAttribute('aria-pressed')).toBe('true');

        const remoteParticipant = {
            identity: `citizens-audio-${remotePresenceKey}-random-id`,
            connectionQuality: 'excellent',
        };
        room.remoteParticipants.set('another-person', remoteParticipant);
        handlers[roomEvent.ParticipantConnected](remoteParticipant);
        expect(globalMuteButton.classList.contains('tw-animate-pulse')).toBe(true);
        expect(document.querySelector(`[data-voice-listener-key="${remotePresenceKey}"]`).classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelector(`[data-voice-listener-key="${ownPresenceKey}"]`).classList.contains('tw-d-none')).toBe(true);
        expect(qualityMarkers).toHaveLength(2);
        qualityMarkers.forEach((marker) => {
            expect(marker.classList.contains('tw-d-none')).toBe(false);
            expect(marker.getAttribute('aria-label')).toBe('Very good connection');
            expect(marker.querySelectorAll('.tw-voice-bar-on')).toHaveLength(4);
        });

        const refreshedMarker = document.createElement('span');
        refreshedMarker.dataset.voiceListenerKey = remotePresenceKey;
        refreshedMarker.classList.add('tw-d-none');
        document.querySelector('#citizens-list-view').appendChild(refreshedMarker);
        const refreshedQualityMarker = document.createElement('span');
        refreshedQualityMarker.dataset.voiceQualityKey = remotePresenceKey;
        refreshedQualityMarker.className = 'tw-d-none';
        refreshedQualityMarker.innerHTML = '<span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>';
        document.querySelector('#citizens-list-view').appendChild(refreshedQualityMarker);
        document.dispatchEvent(new CustomEvent('wk:citizens-list-refreshed'));
        expect(refreshedMarker.classList.contains('tw-d-none')).toBe(false);
        expect(refreshedQualityMarker.classList.contains('tw-d-none')).toBe(false);
        expect(refreshedQualityMarker.getAttribute('aria-label')).toBe('Very good connection');
        room.remoteParticipants.delete('another-person');
        handlers[roomEvent.ParticipantDisconnected](remoteParticipant);
        expect(document.querySelector(`[data-voice-listener-key="${remotePresenceKey}"]`).classList.contains('tw-d-none')).toBe(false);
        expect(refreshedQualityMarker.classList.contains('tw-d-none')).toBe(false);
        expect(refreshedQualityMarker.getAttribute('aria-label')).toBe('Connection quality unknown');
        expect(globalMuteButton.classList.contains('tw-animate-pulse')).toBe(true);

        const audio = document.createElement('audio');
        audio.play = jest.fn().mockResolvedValue(undefined);
        const audioStats = jest.fn()
            .mockResolvedValueOnce(new Map([['audio', {id: 'audio', type: 'inbound-rtp', kind: 'audio', packetsLost: 0, packetsReceived: 100}]]))
            .mockResolvedValueOnce(new Map([['audio', {id: 'audio', type: 'inbound-rtp', kind: 'audio', packetsLost: 5, packetsReceived: 195}]]));
        const remoteAudioTrack = {
            kind: 'audio',
            attach: () => audio,
            detach: () => [audio],
            getRTCStatsReport: audioStats,
        };
        handlers[roomEvent.TrackSubscribed](
            remoteAudioTrack,
            {},
            remoteParticipant,
        );
        handlers[roomEvent.ConnectionQualityChanged]('excellent', remoteParticipant);
        expect(audio.play).toHaveBeenCalledTimes(1);

        room.localParticipant.connectionQuality = 'good';
        const sessionCallsBefore = window.apiFetch.mock.calls.filter(([url]) => url.endsWith('/session/')).length;
        handlers[roomEvent.ConnectionQualityChanged]('good', room.localParticipant);
        await Promise.resolve();
        const sessionCalls = window.apiFetch.mock.calls.filter(([url]) => url.endsWith('/session/'));
        expect(sessionCalls.length).toBe(sessionCallsBefore + 1);
        expect(sessionCalls.at(-1)[1].body.connection_quality).toBe('good');
        handlers[roomEvent.ConnectionQualityChanged]('good', room.localParticipant);
        await Promise.resolve();
        expect(window.apiFetch.mock.calls.filter(([url]) => url.endsWith('/session/')).length).toBe(sessionCallsBefore + 1);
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
        qualityMarkers.forEach((marker) => {
            expect(marker.classList.contains('tw-d-none')).toBe(false);
            expect(marker.getAttribute('aria-label')).toContain('Poor connection');
            expect(marker.querySelectorAll('.tw-voice-bar-on')).toHaveLength(1);
            expect(marker.querySelector('[data-voice-quality-loss]').textContent.replace(',', '.')).toBe('5.0%');
        });
        handlers[roomEvent.TrackUnsubscribed](remoteAudioTrack);
        qualityMarkers.forEach((marker) => {
            expect(marker.getAttribute('aria-label')).toBe('Very good connection');
            expect(marker.querySelectorAll('.tw-voice-bar-on')).toHaveLength(4);
            expect(marker.querySelector('[data-voice-quality-loss]').textContent).toBe('');
        });

        room.localParticipant.connectionQuality = 'poor';
        handlers[roomEvent.ConnectionQualityChanged]('poor', room.localParticipant);
        for (let index = 0; index < 3; index++) await Promise.resolve();
        expect(window.apiFetch.mock.calls.at(-1)[1].body.connection_quality).toBe('poor');

        globalMuteButton.click();
        for (let index = 0; index < 3; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        expect(globalMuteButton.getAttribute('aria-label')).toBe('Microphone off');
        expect(globalMuteButton.getAttribute('aria-pressed')).toBe('false');
        expect(globalMuteButton.classList.contains('tw-btn-primary')).toBe(true);
        expect(window.localStorage.getItem('wikikracja:citizens-audio:muted:anonymous')).toBe('true');
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('true');

        room.state = 'disconnected';
        handlers[roomEvent.Disconnected]();
        expect(globalMuteButton.disabled).toBe(false);
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(fetchMock).toHaveBeenCalledTimes(4);
        expect(mockRoom.options.audioCaptureDefaults.channelCount).toBe(2);
        expect(mockRoom.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);

        const connectedRoom = mockRoom;
        const navigationButton = document.createElement('button');
        navigationButton.dataset.citizensAudioMute = '';
        navigationButton.disabled = true;
        navigationButton.innerHTML = '<i data-microphone-on></i><i data-microphone-off></i>';
        document.body.appendChild(navigationButton);
        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
        expect(navigationButton.disabled).toBe(false);
        expect(navigationButton.getAttribute('aria-pressed')).toBe('false');

        loadCitizensList();
        expect(mockRoom).toBe(connectedRoom);
        expect(fetchMock).toHaveBeenCalledTimes(4);
        navigationButton.click();
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(connectedRoom.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(window.apiFetch).toHaveBeenLastCalledWith('/obywatele/audio/leave/', {method: 'POST', body: {}});
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('false');
        expect(document.querySelector('[data-audio-room-off]').classList.contains('tw-d-none')).toBe(false);
    });

    test('disconnects this session after 30 minutes without interaction', async () => {
        jest.spyOn(window, 'setInterval').mockImplementation(() => 0);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        const handlers = {};
        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
        }
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {muted: body.muted, joined: body.joined === true},
        }));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(29 * 60 * 1000);
        window.dispatchEvent(new Event('pointerdown'));
        await jest.advanceTimersByTimeAsync(30 * 60 * 1000 - 1);
        expect(room.disconnect).not.toHaveBeenCalled();
        await jest.advanceTimersByTimeAsync(1);

        expect(room.disconnect).toHaveBeenCalledTimes(1);
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('false');
        expect(window.apiFetch.mock.calls.some(([url, options]) => url === '/obywatele/audio/session/' && options.body.ready === false)).toBe(true);
    });

    test('active speech in the room keeps the idle disconnect timer alive', async () => {
        jest.spyOn(window, 'setInterval').mockImplementation(() => 0);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        const handlers = {};
        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
        }
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {muted: body.muted, joined: body.joined === true},
        }));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        handlers.activeSpeakersChanged([{isSpeaking: true}]);
        await jest.advanceTimersByTimeAsync(30 * 60 * 1000);
        expect(room.disconnect).not.toHaveBeenCalled();

        handlers.activeSpeakersChanged([]);
        await jest.advanceTimersByTimeAsync(30 * 60 * 1000 - 1);
        expect(room.disconnect).not.toHaveBeenCalled();
        await jest.advanceTimersByTimeAsync(1);
        expect(room.disconnect).toHaveBeenCalledTimes(1);
    });

    test('pulses the microphone icon of the participant who is speaking', async () => {
        const speakerKey = 'd'.repeat(32);
        const otherKey = 'e'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
            <span data-voice-microphone-key="${speakerKey}" data-label-on="Microphone on" data-label-off="Microphone off" class="tw-d-none">
                <i data-voice-microphone-enabled></i><i data-voice-microphone-muted class="tw-d-none"></i>
            </span>
            <span data-voice-microphone-key="${otherKey}" data-label-on="Microphone on" data-label-off="Microphone off" class="tw-d-none">
                <i data-voice-microphone-enabled></i><i data-voice-microphone-muted class="tw-d-none"></i>
            </span>
        `;
        const handlers = {};
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
        }
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {muted: body.muted, joined: body.joined === true},
        }));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        const speakerMarker = document.querySelector(`[data-voice-microphone-key="${speakerKey}"]`);
        const otherMarker = document.querySelector(`[data-voice-microphone-key="${otherKey}"]`);
        handlers.activeSpeakersChanged([{identity: `citizens-audio-${speakerKey}-abc`}]);
        expect(speakerMarker.classList.contains('tw-voice-speaking')).toBe(true);
        expect(otherMarker.classList.contains('tw-voice-speaking')).toBe(false);

        handlers.activeSpeakersChanged([]);
        expect(speakerMarker.classList.contains('tw-voice-speaking')).toBe(false);
        expect(otherMarker.classList.contains('tw-voice-speaking')).toBe(false);

        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 30; index++) await Promise.resolve();
    });

    test('detects a speaking participant from the audio level faster than LiveKit speaker updates', async () => {
        const speakerKey = 'f'.repeat(32);
        let vadSampleValue = 255;
        class MockAudioContext {
            constructor() {
                this.state = 'running';
            }
            resume() { return Promise.resolve(); }
            close() { return Promise.resolve(); }
            createMediaStreamSource() {
                return {connect: jest.fn(), disconnect: jest.fn()};
            }
            createAnalyser() {
                return {
                    fftSize: 512,
                    connect: jest.fn(),
                    disconnect: jest.fn(),
                    getByteTimeDomainData: (buffer) => buffer.fill(vadSampleValue),
                };
            }
        }
        window.AudioContext = MockAudioContext;
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
            <span data-voice-microphone-key="${speakerKey}" data-label-on="Microphone on" data-label-off="Microphone off" class="tw-d-none">
                <i data-voice-microphone-enabled></i><i data-voice-microphone-muted class="tw-d-none"></i>
            </span>
        `;
        const handlers = {};
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
        }
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {muted: body.muted, joined: body.joined === true},
        }));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        const speakerMarker = document.querySelector(`[data-voice-microphone-key="${speakerKey}"]`);
        handlers.trackSubscribed(
            {kind: 'audio', mediaStream: {getAudioTracks: () => [{}]}, attach: () => [], detach: () => []},
            null,
            {identity: `citizens-audio-${speakerKey}-abc`},
        );
        jest.advanceTimersByTime(100);
        expect(speakerMarker.classList.contains('tw-voice-speaking')).toBe(true);

        vadSampleValue = 128;
        jest.advanceTimersByTime(400);
        expect(speakerMarker.classList.contains('tw-voice-speaking')).toBe(false);

        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 30; index++) await Promise.resolve();
        delete window.AudioContext;
    });

    test('stays muted while disconnected and enabling the microphone joins the room', async () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on"
                data-label-off="Microphone off">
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
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0, muted: true, preference_configured: false})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: 'a'.repeat(32), muted: true, preference_configured: true, disconnect_generation: 0})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: true, ready_account_count: 2}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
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
        expect(fetchMock).not.toHaveBeenCalled();
        expect(room).toBeUndefined();
        expect(document.getElementById('global-citizens-audio-mute').disabled).toBe(false);
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('false');
        document.getElementById('global-citizens-audio-mute').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(true);
        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/preference/', {
            method: 'POST',
            body: {muted: true, initialize: false, joined: true, disconnect_generation: 0},
        });
        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/preference/', {
            method: 'POST',
            body: {muted: false, initialize: false},
        });
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('true');
    });

    test('keeps the microphone muted when joining despite a stored unmuted preference', async () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on"
                data-label-off="Microphone off">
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
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: 'a'.repeat(32), muted: true, preference_configured: true, disconnect_generation: 0})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: true, ready_account_count: 2}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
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
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/preference/', {
            method: 'POST',
            body: {muted: true, initialize: false, joined: true, disconnect_generation: 0},
        });
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(false);
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('false');
        expect(document.getElementById('global-citizens-audio-mute').classList.contains('tw-btn-primary')).toBe(true);
    });

    const passiveAudioDom = `
        <button id="global-citizens-audio-join" data-citizens-audio-join
            data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
            data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"></button>
        <button id="global-citizens-audio-mute" data-citizens-audio-mute
            data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
            data-label-on="Microphone on" data-label-off="Microphone off">
            <i data-microphone-on></i><i data-microphone-off></i>
        </button>
        <div id="citizens-audio-tracks"></div>
    `;

    const mockPassiveAudioRoom = (handlers, roomRef) => {
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined), trackPublications: new Map()};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                roomRef.room = this;
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
        }
        return MockRoom;
    };

    const passiveAudioRoomEvent = {
        TrackSubscribed: 'trackSubscribed',
        TrackUnsubscribed: 'trackUnsubscribed',
        ParticipantConnected: 'participantConnected',
        ParticipantDisconnected: 'participantDisconnected',
        Disconnected: 'disconnected',
        Reconnected: 'reconnected',
    };

    const joinPassiveAudioRoom = async ({sessionOwner, tokenOwner}) => {
        const handlers = {};
        const roomRef = {};
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0, muted: true, preference_configured: true})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: 'a'.repeat(32), muted: true, preference_configured: true, disconnect_generation: 0, is_owner: tokenOwner})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: true, ready_account_count: 2, is_owner: sessionOwner()}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
        window.LivekitClient = {Room: mockPassiveAudioRoom(handlers, roomRef), RoomEvent: passiveAudioRoomEvent};

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        return {handlers, roomRef};
    };

    test('passive session never publishes the microphone nor attaches remote audio', async () => {
        document.body.innerHTML = passiveAudioDom;
        const {handlers, roomRef} = await joinPassiveAudioRoom({sessionOwner: () => false, tokenOwner: false});
        const room = roomRef.room;

        expect(room.connect).toHaveBeenCalledWith('wss://voice.example.test', 'signed-token');

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).not.toHaveBeenCalledWith(true);

        const audioElement = document.createElement('audio');
        const track = {kind: 'audio', mediaStream: {getAudioTracks: () => [{}]}, attach: () => [audioElement], detach: () => [audioElement]};
        handlers[passiveAudioRoomEvent.TrackSubscribed](track, null, {identity: `citizens-audio-${'b'.repeat(32)}-remote`});
        expect(document.getElementById('citizens-audio-tracks').contains(audioElement)).toBe(false);
    });

    test('owner session attaches remote audio and publishes the microphone when unmuted', async () => {
        document.body.innerHTML = passiveAudioDom;
        const {handlers, roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const room = roomRef.room;

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);

        const audioElement = document.createElement('audio');
        const track = {kind: 'audio', mediaStream: {getAudioTracks: () => [{}]}, attach: () => [audioElement], detach: () => [audioElement]};
        handlers[passiveAudioRoomEvent.TrackSubscribed](track, null, {identity: `citizens-audio-${'b'.repeat(32)}-remote`});
        expect(document.getElementById('citizens-audio-tracks').contains(audioElement)).toBe(true);
    });

    const soloMicAutoMuteDom = `
        <button id="global-citizens-audio-join" data-citizens-audio-join
            data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
            data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"></button>
        <button id="global-citizens-audio-mute" data-citizens-audio-mute
            data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
            data-label-on="Microphone on" data-label-off="Microphone off"
            data-microphone-auto-muted-label="Microphone was muted automatically.">
            <i data-microphone-on></i><i data-microphone-off></i>
        </button>
        <div id="citizens-audio-tracks"></div>
    `;

    const unmuteInRoom = async (room) => {
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
    };

    const reportRemoteMicrophoneState = (enabled) => {
        const remotePresenceKey = 'c'.repeat(32);
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {detail: {
            presenceKeys: [remotePresenceKey],
            microphoneStates: {[remotePresenceKey]: enabled},
            room_active: true,
            ready_account_count: 2,
        }}));
    };

    test('mutes the microphone automatically after five minutes as the only person with the microphone on', async () => {
        document.body.innerHTML = soloMicAutoMuteDom;
        window.showToast = jest.fn();
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const room = roomRef.room;
        await unmuteInRoom(room);
        const callsBefore = room.localParticipant.setMicrophoneEnabled.mock.calls.length;

        await jest.advanceTimersByTimeAsync(5 * 60 * 1000 - 1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledTimes(callsBefore);

        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        expect(window.showToast).toHaveBeenCalledWith('Microphone was muted automatically.');
    });

    test('does not mute the microphone automatically while another person has the microphone on', async () => {
        document.body.innerHTML = soloMicAutoMuteDom;
        window.showToast = jest.fn();
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const room = roomRef.room;
        await unmuteInRoom(room);
        reportRemoteMicrophoneState(true);
        const callsBefore = room.localParticipant.setMicrophoneEnabled.mock.calls.length;

        await jest.advanceTimersByTimeAsync(10 * 60 * 1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledTimes(callsBefore);
        expect(window.showToast).not.toHaveBeenCalled();
    });

    test('restarts the automatic mute timer when another microphone turns on and off again', async () => {
        document.body.innerHTML = soloMicAutoMuteDom;
        window.showToast = jest.fn();
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const room = roomRef.room;
        await unmuteInRoom(room);
        const callsBefore = room.localParticipant.setMicrophoneEnabled.mock.calls.length;

        await jest.advanceTimersByTimeAsync(4 * 60 * 1000);
        reportRemoteMicrophoneState(true);
        await jest.advanceTimersByTimeAsync(1000);
        reportRemoteMicrophoneState(false);
        await jest.advanceTimersByTimeAsync(4 * 60 * 1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledTimes(callsBefore);

        await jest.advanceTimersByTimeAsync(60 * 1000);
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
    });

    test('cancels the automatic mute timer when the microphone is muted manually', async () => {
        document.body.innerHTML = soloMicAutoMuteDom;
        window.showToast = jest.fn();
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const room = roomRef.room;
        await unmuteInRoom(room);

        await jest.advanceTimersByTimeAsync(4 * 60 * 1000);
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: true}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        const callsBefore = room.localParticipant.setMicrophoneEnabled.mock.calls.length;

        await jest.advanceTimersByTimeAsync(5 * 60 * 1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledTimes(callsBefore);
        expect(window.showToast).not.toHaveBeenCalled();
    });

    test('losing ownership reported by the heartbeat disconnects the room for renegotiation', async () => {
        document.body.innerHTML = passiveAudioDom;
        let sessionOwner = true;
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => sessionOwner, tokenOwner: true});
        const room = roomRef.room;
        const microphoneTrack = {stop: jest.fn()};
        room.localParticipant.trackPublications.set('microphone', {track: microphoneTrack});
        expect(room.disconnect).not.toHaveBeenCalled();

        sessionOwner = false;
        document.dispatchEvent(new Event('visibilitychange'));
        for (let index = 0; index < 12; index++) await Promise.resolve();

        expect(microphoneTrack.stop).toHaveBeenCalled();
        expect(room.disconnect).toHaveBeenCalledWith(false);
    });

    test('uses a screen wake lock while joined to an active room and reacquires it after visibility returns', async () => {
        document.body.innerHTML = passiveAudioDom;
        const sentinels = [];
        const requestWakeLock = jest.fn(() => {
            const sentinel = {
                released: false,
                addEventListener: jest.fn(),
                release: jest.fn(function () {
                    this.released = true;
                    return Promise.resolve();
                }),
            };
            sentinels.push(sentinel);
            return Promise.resolve(sentinel);
        });
        Object.defineProperty(window.navigator, 'wakeLock', {configurable: true, value: {request: requestWakeLock}});

        await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        for (let index = 0; index < 4; index++) await Promise.resolve();

        expect(requestWakeLock).toHaveBeenCalledWith('screen');
        expect(requestWakeLock).toHaveBeenCalledTimes(1);
        expect(sentinels).toHaveLength(1);

        Object.defineProperty(document, 'hidden', {configurable: true, value: true});
        document.dispatchEvent(new Event('visibilitychange'));
        expect(sentinels[0].release).toHaveBeenCalledTimes(1);

        Object.defineProperty(document, 'hidden', {configurable: true, value: false});
        document.dispatchEvent(new Event('visibilitychange'));
        for (let index = 0; index < 4; index++) await Promise.resolve();
        expect(requestWakeLock).toHaveBeenCalledTimes(2);

        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(sentinels[1].release).toHaveBeenCalledTimes(1);
    });

    const unmuteOwnedMicrophone = async (roomRef, restartImplementation) => {
        const room = roomRef.room;
        const mediaTrack = {readyState: 'live', muted: false, enabled: true};
        const localTrack = {mediaStreamTrack: mediaTrack, restartTrack: jest.fn(restartImplementation || (async () => {
            mediaTrack.muted = false;
            mediaTrack.readyState = 'live';
        }))};
        room.localParticipant.getTrackPublication = jest.fn(() => ({track: localTrack}));
        room.localParticipant.setMicrophoneEnabled.mockImplementation(async (enabled) => {
            mediaTrack.enabled = enabled;
        });
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
        return {mediaTrack, localTrack};
    };

    const hideAndRestoreDocument = (whileHidden) => {
        Object.defineProperty(document, 'hidden', {configurable: true, value: true});
        document.dispatchEvent(new Event('visibilitychange'));
        if (whileHidden) whileHidden();
        Object.defineProperty(document, 'hidden', {configurable: true, value: false});
        document.dispatchEvent(new Event('visibilitychange'));
    };

    test('restarts unhealthy microphone capture after returning from the background', async () => {
        document.body.innerHTML = passiveAudioDom;
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const {mediaTrack, localTrack} = await unmuteOwnedMicrophone(roomRef);

        hideAndRestoreDocument(() => {
            mediaTrack.muted = true;
        });
        await jest.advanceTimersByTimeAsync(2000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(localTrack.restartTrack).toHaveBeenCalledTimes(1);
    });

    test('reunmutes logically muted microphone capture after returning from the background', async () => {
        document.body.innerHTML = passiveAudioDom;
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const {mediaTrack, localTrack} = await unmuteOwnedMicrophone(roomRef);
        roomRef.room.localParticipant.setMicrophoneEnabled.mockClear();

        hideAndRestoreDocument(() => {
            mediaTrack.muted = true;
            mediaTrack.enabled = false;
        });
        await jest.advanceTimersByTimeAsync(2000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(localTrack.restartTrack).toHaveBeenCalledTimes(1);
        expect(roomRef.room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(true);
        expect(mediaTrack.enabled).toBe(true);
    });

    test('checks unhealthy microphone capture again after the room reconnects', async () => {
        document.body.innerHTML = passiveAudioDom;
        const {handlers, roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const {mediaTrack, localTrack} = await unmuteOwnedMicrophone(roomRef);

        hideAndRestoreDocument(() => {
            mediaTrack.muted = true;
        });
        for (let index = 0; index < 8; index++) await Promise.resolve();
        roomRef.room.state = 'reconnecting';
        await jest.advanceTimersByTimeAsync(2000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(localTrack.restartTrack).not.toHaveBeenCalled();

        roomRef.room.state = 'connected';
        expect(handlers[passiveAudioRoomEvent.Reconnected]).toBeDefined();
        handlers[passiveAudioRoomEvent.Reconnected]();
        await jest.advanceTimersByTimeAsync(2000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(localTrack.restartTrack).toHaveBeenCalledTimes(1);
    });

    test('does not restart healthy microphone capture after returning from the background', async () => {
        document.body.innerHTML = passiveAudioDom;
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const {localTrack} = await unmuteOwnedMicrophone(roomRef);

        hideAndRestoreDocument();
        await jest.advanceTimersByTimeAsync(2000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(localTrack.restartTrack).not.toHaveBeenCalled();
    });

    test('warns when microphone capture cannot be recovered after backgrounding', async () => {
        jest.spyOn(console, 'warn').mockImplementation(() => {});
        document.body.innerHTML = passiveAudioDom;
        document.getElementById('global-citizens-audio-mute').dataset.microphoneRecoveryFailedLabel = 'Rejoin the group conversation.';
        window.showToast = jest.fn();
        const {roomRef} = await joinPassiveAudioRoom({sessionOwner: () => true, tokenOwner: true});
        const {mediaTrack} = await unmuteOwnedMicrophone(roomRef, async () => {
            throw new Error('microphone unavailable');
        });

        hideAndRestoreDocument(() => {
            mediaTrack.muted = true;
        });
        await jest.advanceTimersByTimeAsync(2000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(window.showToast).toHaveBeenCalledWith('Rejoin the group conversation.');
    });

    test('shows room and microphone icons without joining LiveKit', async () => {
        const intervalSpy = jest.spyOn(window, 'setInterval');
        const speakerKey = 'c'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"
                data-quality-label-excellent="Very good connection"
                data-quality-label-good="Good connection"
                data-quality-label-degraded="Connection quality degraded"
                data-quality-label-poor="Poor connection"
                data-quality-label-lost="Connection lost"
                data-quality-label-unknown="Connection quality unknown"
                data-quality-loss-label="Packet loss"></button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute data-preference-url="/obywatele/audio/preference/"
                data-token-url="/obywatele/audio/token/" data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
            <span data-voice-listener-key="${speakerKey}" class="tw-d-none"></span>
            <span data-voice-microphone-key="${speakerKey}" data-label-on="Microphone on" data-label-off="Microphone off" class="tw-d-none">
                <i data-voice-microphone-enabled class="tw-d-none"></i><i data-voice-microphone-muted></i>
            </span>
            <span data-voice-quality-key="${speakerKey}" class="tw-d-none">
                <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
            </span>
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
            json: async () => ({present: true, presence_keys: [speakerKey], microphone_states: {[speakerKey]: true}, qualities: {[speakerKey]: 'good'}}),
        });
        window.fetch = fetchMock;
        global.fetch = fetchMock;

        let publishedPresenceDetail = null;
        document.addEventListener('wk:citizens-audio-presence', (event) => {
            publishedPresenceDetail ||= event.detail;
        });
        loadCitizensList();
        loadPresenceScript(getSharedWebSocket);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(fetchMock).toHaveBeenCalledWith('/obywatele/audio/presence/', expect.objectContaining({cache: 'no-store'}));
        expect(publishedPresenceDetail).toEqual(expect.objectContaining({ready_account_count: 0}));
        expect(publishedPresenceDetail).not.toHaveProperty('room_active');
        expect(publishedPresenceDetail).not.toHaveProperty('roomActive');
        expect(publishedPresenceDetail).not.toHaveProperty('readyAccountCount');
        expect(intervalSpy).toHaveBeenCalledWith(expect.any(Function), 5000);
        expect(document.getElementById('citizens-audio-sidebar-indicator').classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelector(`[data-voice-listener-key="${speakerKey}"]`).classList.contains('tw-d-none')).toBe(false);
        const microphoneMarker = document.querySelector(`[data-voice-microphone-key="${speakerKey}"]`);
        expect(microphoneMarker.classList.contains('tw-d-none')).toBe(false);
        expect(microphoneMarker.querySelector('[data-voice-microphone-enabled]').classList.contains('tw-d-none')).toBe(false);
        expect(microphoneMarker.querySelector('[data-voice-microphone-muted]').classList.contains('tw-d-none')).toBe(true);
        const qualityMarker = document.querySelector(`[data-voice-quality-key="${speakerKey}"]`);
        expect(qualityMarker.classList.contains('tw-d-none')).toBe(false);
        expect(qualityMarker.getAttribute('aria-label')).toBe('Good connection');
        expect(qualityMarker.querySelectorAll('.tw-voice-bar-on')).toHaveLength(3);
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [speakerKey], microphoneStates: {[speakerKey]: false}},
        }));
        expect(qualityMarker.classList.contains('tw-d-none')).toBe(true);
        expect(microphoneMarker.querySelector('[data-voice-microphone-enabled]').classList.contains('tw-d-none')).toBe(true);
        expect(microphoneMarker.querySelector('[data-voice-microphone-muted]').classList.contains('tw-d-none')).toBe(false);
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('false');
        expect(window.LivekitClient).toBeUndefined();
        expect(getSharedWebSocket).toHaveBeenCalledTimes(2);
    });

    test('failed audio presence polls do not publish room state or hide the sidebar indicator', async () => {
        document.body.innerHTML = `
            <a data-audio-presence-url="/obywatele/audio/presence/">
                <span id="citizens-audio-sidebar-indicator"></span>
            </a>
        `;
        const websocket = {
            isOpen: () => false,
            sendJson: jest.fn(),
            subscribeMessages: jest.fn(),
            subscribeConnection: jest.fn(),
        };
        const getSharedWebSocket = jest.fn(() => websocket);
        const fetchMock = jest.fn().mockResolvedValueOnce({ok: false}).mockRejectedValueOnce(new Error('offline'));
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        let publishedEvents = 0;
        document.addEventListener('wk:citizens-audio-presence', () => {
            publishedEvents += 1;
        });

        loadPresenceScript(getSharedWebSocket);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(publishedEvents).toBe(0);
        expect(document.getElementById('citizens-audio-sidebar-indicator').classList.contains('tw-d-none')).toBe(false);

        await jest.advanceTimersByTimeAsync(5000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(publishedEvents).toBe(0);
        expect(document.getElementById('citizens-audio-sidebar-indicator').classList.contains('tw-d-none')).toBe(false);
    });

    test('publishes sanitized floor updates from presence polling and the shared websocket', async () => {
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
        const speakerKey = 'f'.repeat(32);
        window.fetch = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({
                present: true,
                presence_keys: [],
                microphone_states: {},
                qualities: {},
                floor: {speaker_key: speakerKey, expires_in_ms: 2500, updated_at: 1234},
            }),
        });
        global.fetch = window.fetch;
        const floorEvents = [];
        document.addEventListener('wk:citizens-audio-floor', (event) => {
            floorEvents.push(event.detail);
        });

        loadPresenceScript(getSharedWebSocket);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(floorEvents.at(-1)).toEqual({speaker_key: speakerKey, expires_in_ms: 2500, updated_at: 1234});
        const websocketMessageHandler = websocket.subscribeMessages.mock.calls.at(-1)[0];
        websocketMessageHandler({citizens_audio_floor: {speaker_key: 'not-a-key', expires_in_ms: -10, updated_at: 2000}});
        expect(floorEvents.at(-1)).toEqual({speaker_key: '', expires_in_ms: 0, updated_at: 2000});
    });

    test('marks one participant ready without opening LiveKit until the quorum starts the room', async () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave">
                <i data-audio-room-on class="tw-d-none"></i><i data-audio-room-off></i>
            </button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on() { return this; }
        }
        const fetchMock = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({disconnect_generation: 0, muted: true, preference_configured: true}),
        });
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: false, ready_account_count: 1}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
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
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 20; index++) await Promise.resolve();

        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('true');
        expect(document.querySelector('[data-audio-room-on]').classList.contains('tw-d-none')).toBe(false);
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('false');
        expect(document.getElementById('global-citizens-audio-mute').classList.contains('tw-btn-primary')).toBe(true);
        expect(fetchMock).not.toHaveBeenCalledWith(expect.any(URL), expect.anything());
        expect(room).toBeUndefined();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: true, ready_account_count: 2}}));
        for (let index = 0; index < 20; index++) await Promise.resolve();

        expect(fetchMock).toHaveBeenCalledWith(expect.any(URL), expect.objectContaining({cache: 'no-store'}));
        expect(room.connect).toHaveBeenCalled();
    });

    const soloAudioDom = `
        <button id="global-citizens-audio-join" data-citizens-audio-join
            data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
            data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave">
            <i data-audio-room-on class="tw-d-none"></i><i data-audio-room-off></i>
        </button>
        <button id="global-citizens-audio-mute" data-citizens-audio-mute
            data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
            data-label-on="Microphone on" data-label-off="Microphone off"
            data-microphone-permission-failed-label="Microphone could not be enabled. Check the microphone permission in your browser.">
            <i data-microphone-on class="tw-d-none"></i><i data-microphone-off></i>
        </button>
        <div id="citizens-audio-tracks"></div>
    `;

    const mockSoloAudioNetwork = () => {
        window.fetch = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({disconnect_generation: 0, muted: true, preference_configured: true}),
        });
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: false, ready_account_count: 1}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
    };

    test('asks for microphone permission when enabling the microphone while waiting for participants', async () => {
        const stopMock = jest.fn();
        const getUserMediaMock = jest.fn().mockResolvedValue({getTracks: () => [{stop: stopMock}]});
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getUserMedia: getUserMediaMock},
        });
        window.showToast = jest.fn();
        document.body.innerHTML = soloAudioDom;
        mockSoloAudioNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-mute').click();
        for (let index = 0; index < 30; index++) await Promise.resolve();

        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('true');
        expect(getUserMediaMock).toHaveBeenCalledWith({audio: true});
        expect(stopMock).toHaveBeenCalled();
        expect(window.showToast).not.toHaveBeenCalled();
    });

    test('reverts the microphone and shows a toast when the permission is denied while waiting', async () => {
        const getUserMediaMock = jest.fn().mockRejectedValue(new Error('denied'));
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getUserMedia: getUserMediaMock},
        });
        window.showToast = jest.fn();
        document.body.innerHTML = soloAudioDom;
        mockSoloAudioNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-mute').click();
        for (let index = 0; index < 30; index++) await Promise.resolve();

        expect(getUserMediaMock).toHaveBeenCalledWith({audio: true});
        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('false');
        expect(window.showToast).toHaveBeenCalledWith('Microphone could not be enabled. Check the microphone permission in your browser.');
    });

    test('does not ask for microphone permission when the mute state syncs without a click', async () => {
        const getUserMediaMock = jest.fn().mockResolvedValue({getTracks: () => []});
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getUserMedia: getUserMediaMock},
        });
        document.body.innerHTML = soloAudioDom;
        mockSoloAudioNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 20; index++) await Promise.resolve();
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 12; index++) await Promise.resolve();

        expect(document.getElementById('global-citizens-audio-mute').getAttribute('aria-pressed')).toBe('true');
        expect(getUserMediaMock).not.toHaveBeenCalled();
    });

    test('restores a recent room session after reload without overriding the mute preference', async () => {
        window.performance.getEntriesByType = jest.fn().mockReturnValue([{type: 'reload'}]);
        const generation = 7;
        const lastActivityAt = Date.now() - 1000;
        const sessionId = 'd'.repeat(32);
        window.sessionStorage.setItem(
            'wikikracja:citizens-audio:session:anonymous',
            JSON.stringify({generation, lastActivityAt, sessionId}),
        );
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-initial-joined="true"
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on() { return this; }
        }
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: generation, muted: true, preference_configured: true, joined: true})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', presence_key: 'a'.repeat(32), muted: true, preference_configured: true, disconnect_generation: generation})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {},
        }));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        expect(room.connect).toHaveBeenCalledWith('wss://voice.example.test', 'token');
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(false);
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('true');
        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/session/', expect.objectContaining({
            method: 'POST',
            body: expect.objectContaining({ready: true, session_id: sessionId, disconnect_generation: generation}),
        }));

        expect(window.sessionStorage.getItem('wikikracja:citizens-audio:session:anonymous')).toBe(JSON.stringify({generation, lastActivityAt, sessionId}));
    });

    test('restores the saved joined state after reopening without overriding the mute preference', async () => {
        window.performance.getEntriesByType = jest.fn().mockReturnValue([{type: 'navigate'}]);
        const generation = 7;
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-initial-joined="true"
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on() { return this; }
        }
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: generation, muted: true, preference_configured: true, joined: true})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', presence_key: 'a'.repeat(32), muted: true, preference_configured: true, disconnect_generation: generation})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {},
        }));
        window.LivekitClient = {
            Room: MockRoom,
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
            },
        };

        loadCitizensList();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        expect(room.connect).toHaveBeenCalledWith('wss://voice.example.test', 'token');
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(false);
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('true');
        expect(window.apiFetch.mock.calls.some(([url]) => url === '/obywatele/audio/preference/')).toBe(false);
        const sessionCall = window.apiFetch.mock.calls.find(([url]) => url.endsWith('/session/'));
        expect(sessionCall[1].body).toEqual(expect.objectContaining({ready: true, microphone_enabled: false, disconnect_generation: generation}));
    });

    test('does not restore the joined state when the database preference is off', async () => {
        window.performance.getEntriesByType = jest.fn().mockReturnValue([{type: 'navigate'}]);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-initial-joined="true"
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        const fetchMock = jest.fn().mockResolvedValue({ok: true, json: async () => ({disconnect_generation: 8, muted: true, preference_configured: true, joined: false})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn();

        loadCitizensList();
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(fetchMock).toHaveBeenCalledTimes(1);
        expect(window.apiFetch).not.toHaveBeenCalled();
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('false');
        await jest.advanceTimersByTimeAsync(60000);
        expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    test('retries restoring the saved joined state after temporary unavailability', async () => {
        window.performance.getEntriesByType = jest.fn().mockReturnValue([{type: 'navigate'}]);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-initial-joined="true"
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        const fetchMock = jest.fn()
            .mockRejectedValueOnce(new Error('offline'))
            .mockResolvedValue({ok: true, json: async () => ({disconnect_generation: 7, muted: true, preference_configured: true, joined: true})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({room_active: false, ready_account_count: 1}),
        });

        loadCitizensList();
        for (let index = 0; index < 12; index++) await Promise.resolve();

        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('false');
        expect(fetchMock).toHaveBeenCalledTimes(1);
        expect(window.apiFetch).not.toHaveBeenCalled();

        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 12; index++) await Promise.resolve();

        expect(fetchMock).toHaveBeenCalledTimes(2);
        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('true');
        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/session/', expect.objectContaining({
            method: 'POST',
            body: expect.objectContaining({ready: true, disconnect_generation: 7}),
        }));
        expect(window.apiFetch.mock.calls.some(([url]) => url === '/obywatele/audio/leave/')).toBe(false);
    });

    test('saves the joined preference when joining and leaves all sessions when leaving', async () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-leave-url="/obywatele/audio/leave/"
                data-session-url="/obywatele/audio/session/"
                data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-tracks"></div>
        `;
        const fetchMock = jest.fn().mockResolvedValue({ok: true, json: async () => ({disconnect_generation: 0, muted: true, preference_configured: true, joined: false})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: false, ready_account_count: body.ready ? 1 : 0, disconnect_generation: 0}
                : url.endsWith('/leave/')
                    ? {disconnect_generation: 1}
                    : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 16; index++) await Promise.resolve();

        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('true');
        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/preference/', {
            method: 'POST',
            body: {muted: true, initialize: false, joined: true, disconnect_generation: 0},
        });

        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(document.getElementById('global-citizens-audio-join').getAttribute('aria-pressed')).toBe('false');
        expect(window.apiFetch).toHaveBeenCalledWith('/obywatele/audio/leave/', {method: 'POST', body: {}});
    });

    test('reports downlink audio quality while muted and prefers self-reported quality over unknown', async () => {
        const ownPresenceKey = 'b'.repeat(32);
        const speakerPresenceKey = 'a'.repeat(32);
        const mutedPresenceKey = 'd'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                data-join-label="Join group conversation"
                data-leave-label="Leave group conversation on all devices"
                data-quality-label-excellent="Very good connection"
                data-quality-label-good="Good connection"
                data-quality-label-degraded="Connection quality degraded"
                data-quality-label-poor="Poor connection"
                data-quality-label-lost="Connection lost"
                data-quality-label-unknown="Connection quality unknown"
                data-quality-loss-label="Incoming audio packet loss"
                aria-pressed="false">
                <i data-audio-room-on class="fas fa-volume-high tw-d-none"></i>
                <i data-audio-room-off class="fas fa-volume-xmark tw-text-danger"></i>
            </button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-sdk-url="https://cdn.example.test/livekit.js"
                data-label-on="Microphone on"
                data-label-off="Microphone off"
                aria-pressed="false">
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
            <span data-voice-quality-key="${ownPresenceKey}" class="tw-d-none">
                <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
            </span>
            <span data-voice-quality-key="${speakerPresenceKey}" class="tw-d-none">
                <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
            </span>
            <span data-voice-quality-key="${mutedPresenceKey}" class="tw-d-none">
                <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
            </span>
            <div id="citizens-audio-tracks"></div>
        `;
        const handlers = {};
        let room;
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {connectionQuality: 'unknown', setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
        }
        const roomEvent = {
            TrackSubscribed: 'trackSubscribed',
            TrackUnsubscribed: 'trackUnsubscribed',
            ParticipantConnected: 'participantConnected',
            ParticipantDisconnected: 'participantDisconnected',
            Disconnected: 'disconnected',
            ConnectionQualityChanged: 'connectionQualityChanged',
        };
        const fetchMock = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'signed-token', presence_key: ownPresenceKey, muted: true, preference_configured: true, disconnect_generation: 0})});
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: true, ready_account_count: 2}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
        window.LivekitClient = {Room: MockRoom, RoomEvent: roomEvent};

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: true}));
        for (let index = 0; index < 4; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);

        const mutedParticipant = {identity: `citizens-audio-${mutedPresenceKey}-random`, connectionQuality: 'unknown'};
        room.remoteParticipants.set('muted-remote', mutedParticipant);
        handlers[roomEvent.ParticipantConnected](mutedParticipant);

        let lostDelta = 0;
        let packetsLost = 0;
        let packetsReceived = 0;
        const audioStats = jest.fn().mockImplementation(async () => {
            packetsLost += lostDelta;
            packetsReceived += 100;
            return new Map([['audio', {id: 'audio', type: 'inbound-rtp', kind: 'audio', packetsLost, packetsReceived}]]);
        });
        const audio = document.createElement('audio');
        audio.play = jest.fn().mockResolvedValue(undefined);
        const speakerParticipant = {identity: `citizens-audio-${speakerPresenceKey}-random`, connectionQuality: 'excellent'};
        room.remoteParticipants.set('speaker-remote', speakerParticipant);
        handlers[roomEvent.ParticipantConnected](speakerParticipant);
        handlers[roomEvent.TrackSubscribed](
            {kind: 'audio', attach: () => audio, detach: () => [audio], getRTCStatsReport: audioStats},
            {},
            speakerParticipant,
        );

        const ownQualityMarker = document.querySelector(`[data-voice-quality-key="${ownPresenceKey}"]`);
        const mutedQualityMarker = document.querySelector(`[data-voice-quality-key="${mutedPresenceKey}"]`);

        await jest.advanceTimersByTimeAsync(4000);
        expect(ownQualityMarker.getAttribute('aria-label')).toContain('Very good connection');
        expect(mutedQualityMarker.getAttribute('aria-label')).toBe('Connection quality unknown');

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [speakerPresenceKey, mutedPresenceKey], qualities: {[mutedPresenceKey]: 'good'}},
        }));
        expect(mutedQualityMarker.getAttribute('aria-label')).toBe('Good connection');

        await jest.advanceTimersByTimeAsync(30000);
        const sessionCalls = () => window.apiFetch.mock.calls.filter(([url]) => url.endsWith('/session/'));
        expect(sessionCalls().at(-1)[1].body.connection_quality).toBe('excellent');

        lostDelta = 10;
        await jest.advanceTimersByTimeAsync(14000);
        expect(ownQualityMarker.getAttribute('aria-label')).toContain('Poor connection');
        await jest.advanceTimersByTimeAsync(30000);
        expect(sessionCalls().at(-1)[1].body.connection_quality).toBe('poor');
    });

    test('shows own voice status while waiting for the room and refreshes readiness when the tab resumes', async () => {
        const ownPresenceKey = 'e'.repeat(32);
        document.documentElement.dataset.userId = '7';
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                data-join-label="Join group conversation"
                data-leave-label="Leave group conversation on all devices"
                data-quality-label-excellent="Very good connection"
                data-quality-label-good="Good connection"
                data-quality-label-degraded="Connection quality degraded"
                data-quality-label-poor="Poor connection"
                data-quality-label-lost="Connection lost"
                data-quality-label-unknown="Connection quality unknown"
                data-quality-loss-label="Incoming audio packet loss">
                <i data-audio-room-on class="tw-d-none"></i>
                <i data-audio-room-off></i>
            </button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on"
                data-label-off="Microphone off">
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
            <div data-user-id="7">
                <span data-voice-listener-key="${ownPresenceKey}" class="tw-d-none"></span>
                <span data-voice-microphone-key="${ownPresenceKey}" data-label-on="Microphone on" data-label-off="Microphone off" class="tw-d-none">
                    <i data-voice-microphone-enabled class="tw-d-none"></i>
                    <i data-voice-microphone-muted></i>
                </span>
                <span data-voice-quality-key="${ownPresenceKey}" class="tw-d-none">
                    <span data-voice-quality-bars><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span><span class="tw-voice-bar"></span></span><span data-voice-quality-loss></span>
                </span>
            </div>
            <div id="citizens-audio-tracks"></div>
        `;
        Object.defineProperty(document, 'hidden', {configurable: true, value: false});
        const fetchMock = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({disconnect_generation: 0, muted: true, preference_configured: true}),
        });
        window.fetch = fetchMock;
        global.fetch = fetchMock;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: false, ready_account_count: body.ready ? 1 : 0, disconnect_generation: 0}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true, disconnect_generation: 0},
        }));

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 16; index++) await Promise.resolve();
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: true}));
        for (let index = 0; index < 16; index++) await Promise.resolve();

        const ownListener = document.querySelector('[data-voice-listener-key]');
        const ownMicrophone = document.querySelector('[data-voice-microphone-key]');
        const ownQuality = document.querySelector('[data-voice-quality-key]');
        expect(ownListener.classList.contains('tw-d-none')).toBe(false);
        expect(ownMicrophone.classList.contains('tw-d-none')).toBe(false);
        expect(ownMicrophone.querySelector('[data-voice-microphone-muted]').classList.contains('tw-d-none')).toBe(false);
        expect(ownQuality.classList.contains('tw-d-none')).toBe(false);
        expect(ownQuality.getAttribute('aria-label')).toBe('Connection quality unknown');

        const sessionCalls = () => window.apiFetch.mock.calls.filter(([url]) => url.endsWith('/session/'));
        const previousSessionCallCount = sessionCalls().length;
        document.dispatchEvent(new Event('visibilitychange'));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(sessionCalls()).toHaveLength(previousSessionCallCount + 1);
    });

    test('hides and shows citizen names with the toggle, persisting the choice in localStorage', () => {
        document.body.innerHTML = `
            <button type="button" data-citizen-names-toggle aria-pressed="false">
                <i data-citizen-names-icon="visible"></i>
                <i data-citizen-names-icon="hidden"></i>
            </button>
        `;
        loadCitizensList();

        expect(document.documentElement.getAttribute('data-citizen-names-hidden')).toBe('false');

        document.querySelector('[data-citizen-names-toggle]').click();
        expect(document.documentElement.getAttribute('data-citizen-names-hidden')).toBe('true');
        expect(window.localStorage.getItem('wikikracja:citizens:hide-names')).toBe('true');
        expect(document.querySelector('[data-citizen-names-toggle]').getAttribute('aria-pressed')).toBe('true');

        document.querySelector('[data-citizen-names-toggle]').click();
        expect(document.documentElement.getAttribute('data-citizen-names-hidden')).toBe('false');
        expect(window.localStorage.getItem('wikikracja:citizens:hide-names')).toBe('false');
        expect(document.querySelector('[data-citizen-names-toggle]').getAttribute('aria-pressed')).toBe('false');
    });

    test('restores the hidden names state from localStorage on load', () => {
        window.localStorage.setItem('wikikracja:citizens:hide-names', 'true');
        document.body.innerHTML = `
            <button type="button" data-citizen-names-toggle aria-pressed="false">
                <i data-citizen-names-icon="visible"></i>
                <i data-citizen-names-icon="hidden"></i>
            </button>
        `;
        loadCitizensList();

        expect(document.documentElement.getAttribute('data-citizen-names-hidden')).toBe('true');
        expect(document.querySelector('[data-citizen-names-toggle]').getAttribute('aria-pressed')).toBe('true');
    });

    const screenShareDom = `
        <button id="global-citizens-audio-join" data-citizens-audio-join
            data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
            data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"></button>
        <button id="global-citizens-audio-mute" data-citizens-audio-mute
            data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
            data-label-on="Microphone on" data-label-off="Microphone off"></button>
        <div data-meetings-page>
        <button id="global-citizens-screen-share" data-citizens-screen-share
            data-label-share="Share screen" data-label-stop="Stop sharing screen"
            data-label-unavailable="Needs another participant" class="tw-d-none tw-btn-secondary tw-disabled" disabled>
            <i data-screen-share-off></i><i data-screen-share-on class="tw-d-none"></i><i data-screen-share-busy class="tw-d-none"></i>
            <span data-screen-share-label>Share screen</span>
        </button>
        <p data-meeting-controls-hint data-text-people="Needs another participant">Needs another participant</p>
        <button id="citizens-screen-share-indicator" data-citizens-screen-share-indicator
            data-label="Watch shared screen" data-label-hide="Hide shared screen" class="tw-d-none">
            <i data-screen-share-indicator-icon="visible" class="fas fa-eye tw-d-none"></i><i data-screen-share-indicator-icon="hidden" class="fas fa-eye-slash"></i>
        </button>
        </div>
        <div id="citizens-screen-share-overlay" class="tw-screen-share-overlay tw-d-none"
            data-self-label="You" data-unknown-label="Participant" data-fullscreen-label="Fullscreen"
            data-fullscreen-exit-label="Exit fullscreen"
            data-takeover-note="is now sharing their screen — your share was stopped">
            <div class="tw-screen-share-panel">
                <div class="tw-screen-share-header">
                    <span class="tw-screen-share-title">Shared screen</span>
                    <button type="button" id="citizens-screen-share-close">Close</button>
                </div>
                <div id="citizens-screen-share-grid" class="tw-screen-share-grid"></div>
            </div>
            <button type="button" id="citizens-screen-share-resize" class="tw-screen-share-resize"></button>
        </div>
        <div id="citizens-audio-tracks"></div>
    `;

    const expectedScreenShareCaptureOptions = {
        audio: {restrictOwnAudio: true},
        systemAudio: 'include',
        contentHint: 'detail',
        resolution: {
            width: 2560,
            height: 1440,
            frameRate: 5,
        },
    };
    const expectedScreenSharePublishOptions = {
        screenShareEncoding: {
            maxBitrate: 4000000,
            maxFramerate: 5,
            priority: 'medium',
        },
        degradationPreference: 'maintain-resolution',
    };

    const createMockScreenShareTracks = () => {
        const mediaStreamTrack = {
            readyState: 'live',
            addEventListener: jest.fn(),
            stop: jest.fn(),
        };
        const videoTrack = {
            kind: 'video',
            source: 'screen_share',
            mediaStreamTrack,
            attach: () => document.createElement('video'),
            stop: jest.fn(() => {
                mediaStreamTrack.readyState = 'ended';
                mediaStreamTrack.stop();
            }),
        };
        return [videoTrack];
    };

    const mockScreenShareRoom = (handlers, roomRef) => {
        class MockRoom {
            constructor() {
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {
                    connectionQuality: 'excellent',
                    sid: 'PA_local',
                    trackPublications: new Map(),
                    setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined),
                    createScreenTracks: jest.fn().mockImplementation(async () => {
                        await navigator.mediaDevices.getDisplayMedia({video: true, audio: true});
                        roomRef.screenShareTracks = createMockScreenShareTracks();
                        return roomRef.screenShareTracks;
                    }),
                    publishTrack: jest.fn((track) => {
                        const publication = {source: track.source, kind: track.kind, track};
                        this.localParticipant.trackPublications.set(track, publication);
                        return Promise.resolve(publication);
                    }),
                    unpublishTrack: jest.fn((track) => {
                        this.localParticipant.trackPublications.delete(track);
                        return Promise.resolve({track});
                    }),
                };
                roomRef.room = this;
                roomRef.rooms = roomRef.rooms || [];
                roomRef.rooms.push(this);
            }
            on(event, callback) {
                handlers[event] = callback;
                return this;
            }
            connect = jest.fn().mockResolvedValue(undefined);
            disconnect = jest.fn();
        }
        return MockRoom;
    };

    const mockScreenShareNetwork = () => {
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', presence_key: 'b'.repeat(32), muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/')
                ? {room_active: true, ready_account_count: 2}
                : {muted: body.muted, preference_configured: true, joined: body.joined === true},
        }));
    };

    test('screen share availability follows potential quorum', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        document.body.innerHTML = screenShareDom;
        loadCitizensList();
        const shareButton = document.getElementById('global-citizens-screen-share');
        const otherKey = 'a'.repeat(32);

        expect(shareButton.classList.contains('tw-d-none')).toBe(false);
        expect(shareButton.disabled).toBe(true);
        expect(shareButton.classList.contains('tw-btn-secondary')).toBe(true);
        expect(shareButton.classList.contains('tw-disabled')).toBe(true);
        expect(shareButton.getAttribute('aria-label')).toBe('Needs another participant');
        const hint = document.querySelector('[data-meeting-controls-hint]');
        const visibleLabel = shareButton.querySelector('[data-screen-share-label]');
        // The unavailable state is only flagged on the shared hint; the button keeps the short action label.
        expect(hint.hasAttribute('data-screen-share-unavailable')).toBe(true);
        expect(visibleLabel.textContent).toBe('Share screen');

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [otherKey], microphoneStates: {}, qualities: {}, room_active: false, ready_account_count: 1},
        }));
        expect(shareButton.disabled).toBe(false);
        expect(shareButton.classList.contains('tw-btn-primary')).toBe(true);
        expect(shareButton.classList.contains('tw-btn-secondary')).toBe(false);
        expect(shareButton.classList.contains('tw-disabled')).toBe(false);
        expect(shareButton.getAttribute('aria-label')).toBe('Share screen');
        expect(hint.hasAttribute('data-screen-share-unavailable')).toBe(false);

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [], microphoneStates: {}, qualities: {}, room_active: false, ready_account_count: 0},
        }));
        expect(shareButton.disabled).toBe(true);
        expect(shareButton.classList.contains('tw-btn-secondary')).toBe(true);
        expect(shareButton.classList.contains('tw-disabled')).toBe(true);

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: true, ready_account_count: 2}}));
        expect(shareButton.disabled).toBe(false);
        expect(shareButton.classList.contains('tw-btn-primary')).toBe(true);
    });

    test('presence reads without a room-active boolean do not tear down a connected room', async () => {
        const {roomRef} = await joinScreenShareRoom();
        const room = roomRef.room;

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [], microphoneStates: {}, qualities: {}, ready_account_count: 0},
        }));
        await jest.advanceTimersByTimeAsync(8000);

        expect(room.disconnect).not.toHaveBeenCalled();
    });

    test('inactive room reads use a grace period and active reads cancel pending teardown', async () => {
        const {roomRef} = await joinScreenShareRoom();
        const room = roomRef.room;

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: [], microphoneStates: {}, qualities: {}, room_active: false, ready_account_count: 0},
        }));
        await jest.advanceTimersByTimeAsync(7999);
        expect(room.disconnect).not.toHaveBeenCalled();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: true, ready_account_count: 2}}));
        await jest.advanceTimersByTimeAsync(1000);
        expect(room.disconnect).not.toHaveBeenCalled();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: false, ready_account_count: 0}}));
        await jest.advanceTimersByTimeAsync(7999);
        expect(room.disconnect).not.toHaveBeenCalled();
        await jest.advanceTimersByTimeAsync(1);
        expect(room.disconnect).toHaveBeenCalledWith(false);
    });

    test('screen share button stays hidden without display-media support', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {},
        });
        document.body.innerHTML = screenShareDom;
        loadCitizensList();
        const shareButton = document.getElementById('global-citizens-screen-share');
        expect(shareButton.classList.contains('tw-d-none')).toBe(true);
    });

    test('clicking an available share button joins, waits for connection and starts sharing', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        document.body.innerHTML = screenShareDom;
        const handlers = {};
        const roomRef = {};
        window.LivekitClient = {
            Room: mockScreenShareRoom(handlers, roomRef),
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
                LocalTrackPublished: 'localTrackPublished',
                LocalTrackUnpublished: 'localTrackUnpublished',
            },
        };
        mockScreenShareNetwork();

        loadCitizensList();
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {
            detail: {presenceKeys: ['a'.repeat(32)], microphoneStates: {}, qualities: {}, room_active: false, ready_account_count: 1},
        }));
        const shareButton = document.getElementById('global-citizens-screen-share');
        expect(shareButton.disabled).toBe(false);
        shareButton.click();
        for (let index = 0; index < 48; index++) await Promise.resolve();

        expect(roomRef.room).toBeDefined();
        expect(roomRef.room.connect).toHaveBeenCalled();
        expect(roomRef.room.localParticipant.createScreenTracks).toHaveBeenCalledWith(expectedScreenShareCaptureOptions);
        expect(roomRef.room.localParticipant.publishTrack).toHaveBeenCalledWith(roomRef.screenShareTracks[0], expectedScreenSharePublishOptions);
    });

    test('publishes and stops screen sharing from the topbar button', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        document.body.innerHTML = screenShareDom;
        const handlers = {};
        const roomRef = {};
        window.LivekitClient = {
            Room: mockScreenShareRoom(handlers, roomRef),
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
                LocalTrackPublished: 'localTrackPublished',
                LocalTrackUnpublished: 'localTrackUnpublished',
            },
        };
        mockScreenShareNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(roomRef.room).toBeDefined();
        window.fetch = jest.fn().mockRejectedValue(new Error('offline'));
        global.fetch = window.fetch;
        window.apiFetch = jest.fn().mockRejectedValue(new Error('offline'));

        const shareButton = document.getElementById('global-citizens-screen-share');
        expect(shareButton.disabled).toBe(false);
        expect(shareButton.classList.contains('tw-d-none')).toBe(false);
        shareButton.click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(roomRef.room.localParticipant.createScreenTracks).toHaveBeenCalledWith(expectedScreenShareCaptureOptions);
        expect(roomRef.room.localParticipant.publishTrack).toHaveBeenCalledWith(roomRef.screenShareTracks[0], expectedScreenSharePublishOptions);

        const localVideoEl = document.createElement('video');
        roomRef.screenShareTracks[0].attach = () => localVideoEl;
        handlers.localTrackPublished({
            source: 'screen_share',
            kind: 'video',
            track: roomRef.screenShareTracks[0],
        });
        expect(shareButton.getAttribute('aria-pressed')).toBe('true');
        expect(shareButton.getAttribute('aria-label')).toBe('Stop sharing screen');
        expect(shareButton.classList.contains('tw-btn-success')).toBe(true);

        const grid = document.getElementById('citizens-screen-share-grid');
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(1);
        expect(grid.querySelector('.tw-screen-share-name').textContent).toContain('You');
        expect(document.getElementById('citizens-screen-share-indicator').classList.contains('tw-d-none')).toBe(false);
        expect(document.getElementById('citizens-screen-share-overlay').classList.contains('tw-d-none')).toBe(true);

        shareButton.click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(roomRef.room.localParticipant.unpublishTrack).toHaveBeenCalledWith(roomRef.screenShareTracks[0], true);
        expect(roomRef.screenShareTracks[0].stop).toHaveBeenCalled();
        handlers.localTrackUnpublished({source: 'screen_share', kind: 'video', track: roomRef.screenShareTracks[0]});
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(0);
        expect(shareButton.getAttribute('aria-pressed')).toBe('false');
        expect(shareButton.getAttribute('aria-label')).toBe('Share screen');
        expect(document.getElementById('citizens-screen-share-indicator').classList.contains('tw-d-none')).toBe(true);
    });

    test('republishes an uninterrupted screen share after transient room teardown without recapturing', async () => {
        const getDisplayMedia = jest.fn().mockResolvedValue({});
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia},
        });
        const {handlers, roomRef} = await joinScreenShareRoom();
        await startLocalScreenShare(handlers, roomRef);
        const sharedTrack = roomRef.screenShareTracks[0];
        const firstRoom = findRoomPublishingTrack(roomRef, sharedTrack);
        const shareButton = document.getElementById('global-citizens-screen-share');
        expect(document.getElementById('citizens-screen-share-grid').querySelectorAll('.tw-screen-share-tile')).toHaveLength(1);

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: false, ready_account_count: 0}}));
        await jest.advanceTimersByTimeAsync(8000);

        expect(firstRoom.disconnect).toHaveBeenCalledWith(false);
        expect(sharedTrack.stop).not.toHaveBeenCalled();
        expect(shareButton.getAttribute('aria-pressed')).toBe('true');
        expect(shareButton.classList.contains('tw-btn-success')).toBe(true);
        expect(document.getElementById('citizens-screen-share-grid').querySelectorAll('.tw-screen-share-tile')).toHaveLength(0);

        window.fetch = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({url: 'wss://voice.example.test', token: 'reconnect-token', presence_key: 'b'.repeat(32), muted: true, preference_configured: true, disconnect_generation: 0}),
        });
        global.fetch = window.fetch;
        const captureCountBeforeReconnect = getDisplayMedia.mock.calls.length;
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: true, ready_account_count: 2}}));
        for (let index = 0; index < 48; index++) await Promise.resolve();

        const republishingRoom = roomRef.rooms.find((candidate) =>
            candidate !== firstRoom && candidate.localParticipant.publishTrack.mock.calls.some(([publishedTrack]) => publishedTrack === sharedTrack));
        expect(republishingRoom).toBeDefined();
        expect(republishingRoom.localParticipant.createScreenTracks).not.toHaveBeenCalled();
        expect(getDisplayMedia).toHaveBeenCalledTimes(captureCountBeforeReconnect);
        expect(sharedTrack.stop).not.toHaveBeenCalled();
        expect(shareButton.getAttribute('aria-pressed')).toBe('true');
        expect(shareButton.classList.contains('tw-btn-success')).toBe(true);

        handlers.localTrackPublished({source: 'screen_share', kind: 'video', track: sharedTrack});
        expect(document.getElementById('citizens-screen-share-grid').querySelectorAll('.tw-screen-share-tile')).toHaveLength(1);
    });

    test('ended screen share capture is not republished after reconnect', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        const {handlers, roomRef} = await joinScreenShareRoom();
        await startLocalScreenShare(handlers, roomRef);
        const sharedTrack = roomRef.screenShareTracks[0];
        const firstRoom = findRoomPublishingTrack(roomRef, sharedTrack);
        const shareButton = document.getElementById('global-citizens-screen-share');

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: false, ready_account_count: 0}}));
        await jest.advanceTimersByTimeAsync(8000);
        expect(firstRoom.disconnect).toHaveBeenCalledWith(false);
        sharedTrack.mediaStreamTrack.readyState = 'ended';

        window.fetch = jest.fn().mockResolvedValue({
            ok: true,
            json: async () => ({url: 'wss://voice.example.test', token: 'reconnect-token', presence_key: 'b'.repeat(32), muted: true, preference_configured: true, disconnect_generation: 0}),
        });
        global.fetch = window.fetch;
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: {room_active: true, ready_account_count: 2}}));
        for (let index = 0; index < 48; index++) await Promise.resolve();

        expect(roomRef.rooms.some((candidate) =>
            candidate !== firstRoom && candidate.localParticipant.publishTrack.mock.calls.some(([publishedTrack]) => publishedTrack === sharedTrack))).toBe(false);
        expect(sharedTrack.stop).toHaveBeenCalled();
        expect(shareButton.getAttribute('aria-pressed')).toBe('false');
        expect(shareButton.classList.contains('tw-btn-success')).toBe(false);
    });

    test('leaving the voice room stops screen share capture', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        const {handlers, roomRef} = await joinScreenShareRoom();
        await startLocalScreenShare(handlers, roomRef);
        const sharedTrack = roomRef.screenShareTracks[0];
        const firstRoom = findRoomPublishingTrack(roomRef, sharedTrack);

        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(sharedTrack.stop).toHaveBeenCalled();
        expect(firstRoom.disconnect.mock.calls[0]).toEqual([]);
        expect(document.getElementById('global-citizens-screen-share').getAttribute('aria-pressed')).toBe('false');
    });

    test('pagehide stops screen share capture', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        const {handlers, roomRef} = await joinScreenShareRoom();
        await startLocalScreenShare(handlers, roomRef);
        const sharedTrack = roomRef.screenShareTracks[0];

        window.dispatchEvent(new Event('pagehide'));

        expect(sharedTrack.stop).toHaveBeenCalled();
        expect(findRoomPublishingTrack(roomRef, sharedTrack).disconnect.mock.calls[0]).toEqual([]);
        expect(document.getElementById('global-citizens-screen-share').getAttribute('aria-pressed')).toBe('false');
    });

    test('auto-opens the overlay for remote screen shares and respects manual dismissal', async () => {
        document.body.innerHTML = screenShareDom;
        const handlers = {};
        const roomRef = {};
        window.LivekitClient = {
            Room: mockScreenShareRoom(handlers, roomRef),
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
                LocalTrackPublished: 'localTrackPublished',
                LocalTrackUnpublished: 'localTrackUnpublished',
            },
        };
        mockScreenShareNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        window.fetch = jest.fn().mockRejectedValue(new Error('offline'));
        global.fetch = window.fetch;
        window.apiFetch = jest.fn().mockRejectedValue(new Error('offline'));

        const overlay = document.getElementById('citizens-screen-share-overlay');
        const grid = document.getElementById('citizens-screen-share-grid');
        const indicator = document.getElementById('citizens-screen-share-indicator');
        const visibleIcon = indicator.querySelector('[data-screen-share-indicator-icon="visible"]');
        const hiddenIcon = indicator.querySelector('[data-screen-share-indicator-icon="hidden"]');
        const sharer = {identity: 'citizens-audio-aaa-bbb', name: 'Alice'};
        const shareVideoEl = document.createElement('video');
        const shareTrack = {kind: 'video', source: 'screen_share', attach: () => shareVideoEl};
        handlers.trackSubscribed(shareTrack, {source: 'screen_share'}, sharer);

        expect(overlay.classList.contains('tw-d-none')).toBe(false);
        expect(indicator.classList.contains('tw-d-none')).toBe(false);
        expect(visibleIcon.classList.contains('fa-eye')).toBe(true);
        expect(hiddenIcon.classList.contains('fa-eye-slash')).toBe(true);
        expect(visibleIcon.classList.contains('tw-d-none')).toBe(false);
        expect(hiddenIcon.classList.contains('tw-d-none')).toBe(true);
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(1);
        expect(grid.querySelector('.tw-screen-share-name').textContent).toBe('Alice');

        const shareAudioEl = document.createElement('audio');
        shareAudioEl.play = jest.fn().mockResolvedValue(undefined);
        const shareAudioTrack = {kind: 'audio', source: 'screen_share_audio', attach: () => shareAudioEl, detach: () => [shareAudioEl]};
        handlers.trackSubscribed(shareAudioTrack, {source: 'screen_share_audio'}, sharer);
        expect(document.getElementById('citizens-audio-tracks').contains(shareAudioEl)).toBe(true);
        expect(shareAudioEl.play).toHaveBeenCalled();

        document.getElementById('citizens-screen-share-close').click();
        expect(overlay.classList.contains('tw-d-none')).toBe(true);

        handlers.trackUnsubscribed(shareTrack, {source: 'screen_share'}, sharer);
        handlers.trackUnsubscribed(shareAudioTrack, {source: 'screen_share_audio'}, sharer);
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(0);
        expect(indicator.classList.contains('tw-d-none')).toBe(true);
        expect(document.getElementById('citizens-audio-tracks').contains(shareAudioEl)).toBe(false);

        const secondSharer = {identity: 'citizens-audio-ccc-ddd', name: 'Bob'};
        const secondVideoEl = document.createElement('video');
        handlers.trackSubscribed({kind: 'video', source: 'screen_share', attach: () => secondVideoEl}, {source: 'screen_share'}, secondSharer);
        expect(overlay.classList.contains('tw-d-none')).toBe(false);

        overlay.classList.add('tw-d-none');
        document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'}));
        expect(overlay.classList.contains('tw-d-none')).toBe(true);

        const thirdSharer = {identity: 'citizens-audio-eee-fff', name: 'Carol'};
        handlers.trackSubscribed({kind: 'video', source: 'screen_share', attach: () => document.createElement('video')}, {source: 'screen_share'}, thirdSharer);
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(2);
        expect(overlay.classList.contains('tw-d-none')).toBe(true);

        handlers.trackUnsubscribed({kind: 'video', source: 'screen_share'}, {source: 'screen_share'}, sharer);
        handlers.trackUnsubscribed({kind: 'video', source: 'screen_share'}, {source: 'screen_share'}, secondSharer);
        handlers.trackUnsubscribed({kind: 'video', source: 'screen_share'}, {source: 'screen_share'}, thirdSharer);
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(0);

        const fourthSharer = {identity: 'citizens-audio-ggg-hhh', name: 'Dave'};
        handlers.trackSubscribed({kind: 'video', source: 'screen_share', attach: () => document.createElement('video')}, {source: 'screen_share'}, fourthSharer);
        expect(overlay.classList.contains('tw-d-none')).toBe(false);

        indicator.click();
        expect(overlay.classList.contains('tw-d-none')).toBe(true);
        expect(indicator.getAttribute('aria-pressed')).toBe('false');
        expect(indicator.getAttribute('aria-label')).toBe('Watch shared screen');
        expect(visibleIcon.classList.contains('tw-d-none')).toBe(true);
        expect(hiddenIcon.classList.contains('tw-d-none')).toBe(false);

        indicator.click();
        expect(overlay.classList.contains('tw-d-none')).toBe(false);
        expect(indicator.getAttribute('aria-pressed')).toBe('true');
        expect(indicator.getAttribute('aria-label')).toBe('Hide shared screen');
        expect(visibleIcon.classList.contains('tw-d-none')).toBe(false);
        expect(hiddenIcon.classList.contains('tw-d-none')).toBe(true);

        indicator.click();
        expect(overlay.classList.contains('tw-d-none')).toBe(true);
        expect(indicator.getAttribute('aria-pressed')).toBe('false');

        const fifthSharer = {identity: 'citizens-audio-jjj-kkk', name: 'Erin'};
        handlers.trackSubscribed({kind: 'video', source: 'screen_share', attach: () => document.createElement('video')}, {source: 'screen_share'}, fifthSharer);
        expect(overlay.classList.contains('tw-d-none')).toBe(true);
        indicator.click();
        expect(overlay.classList.contains('tw-d-none')).toBe(false);
        expect(indicator.getAttribute('aria-pressed')).toBe('true');
    });

    test('drags and resizes the screen share overlay on desktop pointers', async () => {
        window.matchMedia = jest.fn().mockReturnValue({
            matches: true,
            media: '(pointer: fine) and (min-width: 700px)',
            addEventListener: jest.fn(),
            removeEventListener: jest.fn(),
            addListener: jest.fn(),
            removeListener: jest.fn(),
        });
        document.body.innerHTML = screenShareDom;
        const handlers = {};
        const roomRef = {};
        window.LivekitClient = {
            Room: mockScreenShareRoom(handlers, roomRef),
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
                LocalTrackPublished: 'localTrackPublished',
                LocalTrackUnpublished: 'localTrackUnpublished',
            },
        };
        mockScreenShareNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        window.fetch = jest.fn().mockRejectedValue(new Error('offline'));
        global.fetch = window.fetch;
        window.apiFetch = jest.fn().mockRejectedValue(new Error('offline'));

        const sharer = {identity: 'citizens-audio-aaa-bbb', name: 'Alice'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            sharer,
        );

        const overlay = document.getElementById('citizens-screen-share-overlay');
        const header = overlay.querySelector('.tw-screen-share-header');
        const grip = document.getElementById('citizens-screen-share-resize');
        overlay.setPointerCapture = jest.fn();
        overlay.releasePointerCapture = jest.fn();
        overlay.hasPointerCapture = jest.fn().mockReturnValue(false);
        const setRect = (left, top, width, height) => {
            overlay.getBoundingClientRect = jest.fn(() => ({
                left, top, width, height,
                right: left + width, bottom: top + height,
                x: left, y: top, toJSON: () => ({}),
            }));
        };
        const firePointer = (target, type, clientX, clientY, pointerId = 1) => {
            const event = new MouseEvent(type, {bubbles: true, clientX, clientY, button: 0});
            Object.defineProperty(event, 'pointerId', {value: pointerId});
            Object.defineProperty(event, 'pointerType', {value: 'mouse'});
            target.dispatchEvent(event);
        };

        setRect(100, 50, 400, 300);
        firePointer(header, 'pointerdown', 200, 150, 1);
        firePointer(overlay, 'pointermove', 250, 200, 1);
        firePointer(overlay, 'pointerup', 250, 200, 1);
        expect(overlay.style.left).toBe('150px');
        expect(overlay.style.top).toBe('100px');
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('');
        expect(overlay.classList.contains('tw-screen-share-overlay--gesture')).toBe(false);

        setRect(150, 100, 400, 300);
        firePointer(grip, 'pointerdown', 450, 350, 2);
        expect(overlay.classList.contains('tw-screen-share-overlay--gesture')).toBe(true);
        firePointer(overlay, 'pointermove', 490, 390, 2);
        firePointer(overlay, 'pointerup', 490, 390, 2);
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('440px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('340px');
        expect(overlay.style.left).toBe('150px');
        expect(overlay.style.top).toBe('100px');

        const expectResizeDrag = (direction, startX, startY, endX, endY, expected, pointerId) => {
            setRect(150, 100, 400, 300);
            firePointer(overlay, 'pointerdown', startX, startY, pointerId);
            expect(overlay.dataset.resizeDirection).toBe(direction);
            firePointer(overlay, 'pointermove', endX, endY, pointerId);
            firePointer(overlay, 'pointerup', endX, endY, pointerId);
            expect(overlay.style.left).toBe(`${expected.left}px`);
            expect(overlay.style.top).toBe(`${expected.top}px`);
            expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe(`${expected.width}px`);
            expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe(`${expected.height}px`);
        };
        [
            ['w', 150, 250, 110, 250, {left: 110, top: 100, width: 440, height: 300}],
            ['e', 550, 250, 590, 250, {left: 150, top: 100, width: 440, height: 300}],
            ['n', 350, 100, 350, 70, {left: 150, top: 70, width: 400, height: 330}],
            ['s', 350, 400, 350, 430, {left: 150, top: 100, width: 400, height: 330}],
            ['nw', 150, 100, 110, 70, {left: 110, top: 70, width: 440, height: 330}],
            ['ne', 550, 100, 590, 70, {left: 150, top: 70, width: 440, height: 330}],
            ['sw', 150, 400, 110, 430, {left: 110, top: 100, width: 440, height: 330}],
            ['se', 550, 400, 590, 430, {left: 150, top: 100, width: 440, height: 330}],
        ].forEach(([direction, startX, startY, endX, endY, expected], index) => {
            expectResizeDrag(direction, startX, startY, endX, endY, expected, index + 10);
        });

        setRect(150, 100, 400, 300);
        firePointer(header, 'pointerdown', 350, 105, 30);
        expect(overlay.dataset.resizeDirection).toBe('n');
        firePointer(overlay, 'pointermove', 350, 70, 30);
        firePointer(overlay, 'pointerup', 350, 70, 30);
        expect(overlay.style.left).toBe('150px');
        expect(overlay.style.top).toBe('65px');
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('400px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('335px');

        setRect(150, 100, 456, 340);
        grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('472px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('340px');

        setRect(150, 100, 472, 340);
        grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', shiftKey: true, bubbles: true}));
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('472px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('388px');

        setRect(150, 100, 472, 388);
        grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowLeft', bubbles: true}));
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('456px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('388px');

        handlers.trackUnsubscribed({kind: 'video', source: 'screen_share'}, {source: 'screen_share'}, sharer);
    });

    test('resizes freely without coupling to the shared screen aspect ratio', async () => {
        window.matchMedia = jest.fn().mockReturnValue({
            matches: true,
            media: '(pointer: fine) and (min-width: 700px)',
            addEventListener: jest.fn(),
            removeEventListener: jest.fn(),
            addListener: jest.fn(),
            removeListener: jest.fn(),
        });
        document.body.innerHTML = screenShareDom;
        const handlers = {};
        const roomRef = {};
        window.LivekitClient = {
            Room: mockScreenShareRoom(handlers, roomRef),
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
                LocalTrackPublished: 'localTrackPublished',
                LocalTrackUnpublished: 'localTrackUnpublished',
            },
        };
        mockScreenShareNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        window.fetch = jest.fn().mockRejectedValue(new Error('offline'));
        global.fetch = window.fetch;
        window.apiFetch = jest.fn().mockRejectedValue(new Error('offline'));

        const videoEl = document.createElement('video');
        Object.defineProperty(videoEl, 'videoWidth', {value: 1600});
        Object.defineProperty(videoEl, 'videoHeight', {value: 900});
        const sharer = {identity: 'citizens-audio-aaa-bbb', name: 'Alice'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => videoEl},
            {source: 'screen_share'},
            sharer,
        );
        expect(videoEl.className).toBe('tw-screen-share-video');
        expect(videoEl.style.getPropertyValue('--tw-video-ar')).toBe('');

        const overlay = document.getElementById('citizens-screen-share-overlay');
        const grip = document.getElementById('citizens-screen-share-resize');
        overlay.setPointerCapture = jest.fn();
        overlay.releasePointerCapture = jest.fn();
        overlay.hasPointerCapture = jest.fn().mockReturnValue(false);
        overlay.getBoundingClientRect = jest.fn(() => ({
            left: 150, top: 100, width: 400, height: 300,
            right: 550, bottom: 400, x: 150, y: 100, toJSON: () => ({}),
        }));
        const firePointer = (target, type, clientX, clientY, pointerId = 1) => {
            const event = new MouseEvent(type, {bubbles: true, clientX, clientY, button: 0});
            Object.defineProperty(event, 'pointerId', {value: pointerId});
            Object.defineProperty(event, 'pointerType', {value: 'mouse'});
            target.dispatchEvent(event);
        };

        firePointer(grip, 'pointerdown', 450, 350, 1);
        firePointer(overlay, 'pointermove', 490, 390, 1);
        firePointer(overlay, 'pointerup', 490, 390, 1);
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('440px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('340px');

        overlay.getBoundingClientRect = jest.fn(() => ({
            left: 150, top: 100, width: 440, height: 340,
            right: 590, bottom: 440, x: 150, y: 100, toJSON: () => ({}),
        }));
        grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('456px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('340px');

        const secondSharer = {identity: 'citizens-audio-ccc-ddd', name: 'Bob'};
        const secondVideoEl = document.createElement('video');
        Object.defineProperty(secondVideoEl, 'videoWidth', {value: 1920});
        Object.defineProperty(secondVideoEl, 'videoHeight', {value: 1080});
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => secondVideoEl},
            {source: 'screen_share'},
            secondSharer,
        );
        overlay.getBoundingClientRect = jest.fn(() => ({
            left: 150, top: 100, width: 456, height: 340,
            right: 606, bottom: 440, x: 150, y: 100, toJSON: () => ({}),
        }));
        firePointer(grip, 'pointerdown', 600, 430, 2);
        firePointer(overlay, 'pointermove', 630, 450, 2);
        firePointer(overlay, 'pointerup', 630, 450, 2);
        expect(overlay.style.getPropertyValue('--tw-ss-width')).toBe('486px');
        expect(overlay.style.getPropertyValue('--tw-ss-height')).toBe('360px');

        handlers.trackUnsubscribed({kind: 'video', source: 'screen_share'}, {source: 'screen_share'}, sharer);
        handlers.trackUnsubscribed({kind: 'video', source: 'screen_share'}, {source: 'screen_share'}, secondSharer);
    });

    const joinScreenShareRoom = async () => {
        document.body.innerHTML = screenShareDom;
        const handlers = {};
        const roomRef = {};
        window.LivekitClient = {
            Room: mockScreenShareRoom(handlers, roomRef),
            RoomEvent: {
                TrackSubscribed: 'trackSubscribed',
                TrackUnsubscribed: 'trackUnsubscribed',
                ParticipantConnected: 'participantConnected',
                ParticipantDisconnected: 'participantDisconnected',
                ActiveSpeakersChanged: 'activeSpeakersChanged',
                Disconnected: 'disconnected',
                LocalTrackPublished: 'localTrackPublished',
                LocalTrackUnpublished: 'localTrackUnpublished',
            },
        };
        mockScreenShareNetwork();

        loadCitizensList();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        window.fetch = jest.fn().mockRejectedValue(new Error('offline'));
        global.fetch = window.fetch;
        window.apiFetch = jest.fn().mockRejectedValue(new Error('offline'));
        return {handlers, roomRef};
    };

    const startLocalScreenShare = async (handlers, roomRef) => {
        document.getElementById('global-citizens-screen-share').click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        handlers.localTrackPublished({
            source: 'screen_share',
            kind: 'video',
            track: roomRef.screenShareTracks[0],
        });
        for (let index = 0; index < 4; index++) await Promise.resolve();
    };

    test('leaves screen share resolution unconstrained on Safari 17', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        const {handlers, roomRef} = await joinScreenShareRoom();
        window.LivekitClient.getBrowser = jest.fn(() => ({name: 'Safari', version: '17.5'}));

        await startLocalScreenShare(handlers, roomRef);

        const expectedCaptureOptions = {...expectedScreenShareCaptureOptions};
        delete expectedCaptureOptions.resolution;
        expect(roomRef.room.localParticipant.createScreenTracks).toHaveBeenCalledWith(expectedCaptureOptions);
    });

    const findRoomPublishingTrack = (roomRef, track) => roomRef.rooms.find((candidate) =>
        candidate.localParticipant.publishTrack.mock.calls.some(([publishedTrack]) => publishedTrack === track));

    test('stops own screen share when a clearly newer remote share appears', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        window.showToast = jest.fn();
        const {handlers, roomRef} = await joinScreenShareRoom();
        await startLocalScreenShare(handlers, roomRef);
        expect(roomRef.room.localParticipant.createScreenTracks).toHaveBeenCalledTimes(1);

        await jest.advanceTimersByTimeAsync(2000);
        const sharer = {sid: 'PA_older', identity: 'citizens-audio-bbb-ccc', name: 'Bob'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            sharer,
        );
        for (let index = 0; index < 12; index++) await Promise.resolve();

        expect(roomRef.room.localParticipant.unpublishTrack).toHaveBeenCalledWith(roomRef.screenShareTracks[0], true);
        expect(window.showToast).toHaveBeenCalledWith('Bob is now sharing their screen — your share was stopped');

        handlers.localTrackUnpublished({source: 'screen_share', kind: 'video', track: roomRef.screenShareTracks[0]});
        const grid = document.getElementById('citizens-screen-share-grid');
        expect(grid.querySelectorAll('.tw-screen-share-tile')).toHaveLength(1);
        expect(grid.querySelector('.tw-screen-share-name').textContent).toBe('Bob');
        expect(document.getElementById('global-citizens-screen-share').getAttribute('aria-pressed')).toBe('false');
        delete window.showToast;
    });

    test('resolves simultaneous shares by sid and ignores older claims', async () => {
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {getDisplayMedia: jest.fn().mockResolvedValue({})},
        });
        window.showToast = jest.fn();
        const {handlers, roomRef} = await joinScreenShareRoom();

        const alice = {sid: 'PA_alice', identity: 'citizens-audio-aaa-111', name: 'Alice'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            alice,
        );

        await jest.advanceTimersByTimeAsync(2000);
        await startLocalScreenShare(handlers, roomRef);
        expect(roomRef.room.localParticipant.createScreenTracks).toHaveBeenCalledTimes(1);
        expect(document.getElementById('global-citizens-screen-share').getAttribute('aria-pressed')).toBe('true');
        expect(document.getElementById('citizens-screen-share-grid').querySelectorAll('.tw-screen-share-tile')).toHaveLength(2);

        const bob = {sid: 'PA_bob', identity: 'citizens-audio-bbb-222', name: 'Bob'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            bob,
        );
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(roomRef.room.localParticipant.unpublishTrack).not.toHaveBeenCalled();
        expect(document.getElementById('global-citizens-screen-share').getAttribute('aria-pressed')).toBe('true');

        const carol = {sid: 'PB_carol', identity: 'citizens-audio-ccc-333', name: 'Carol'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            carol,
        );
        for (let index = 0; index < 12; index++) await Promise.resolve();

        expect(roomRef.room.localParticipant.unpublishTrack).toHaveBeenCalledWith(roomRef.screenShareTracks[0], true);
        expect(window.showToast).toHaveBeenCalledWith('Carol is now sharing their screen — your share was stopped');
        delete window.showToast;
    });

    test('toggles tile fullscreen and swaps the button icon and label', async () => {
        const {handlers} = await joinScreenShareRoom();
        const sharer = {identity: 'citizens-audio-aaa-bbb', name: 'Alice'};
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            sharer,
        );

        const tile = document.querySelector('.tw-screen-share-tile');
        const button = tile.querySelector('.tw-screen-share-fullscreen');
        const icon = button.querySelector('i');
        expect(icon.classList.contains('fa-expand')).toBe(true);
        expect(button.getAttribute('aria-label')).toBe('Fullscreen');

        const requestFs = jest.fn().mockResolvedValue(undefined);
        tile.requestFullscreen = requestFs;
        button.click();
        expect(requestFs).toHaveBeenCalledTimes(1);

        let fsElement = null;
        Object.defineProperty(document, 'fullscreenElement', {configurable: true, get: () => fsElement});
        document.exitFullscreen = jest.fn().mockResolvedValue(undefined);
        fsElement = tile;
        document.dispatchEvent(new Event('fullscreenchange'));
        expect(icon.classList.contains('fa-compress')).toBe(true);
        expect(icon.classList.contains('fa-expand')).toBe(false);
        expect(button.getAttribute('aria-label')).toBe('Exit fullscreen');

        button.click();
        expect(document.exitFullscreen).toHaveBeenCalledTimes(1);
        expect(requestFs).toHaveBeenCalledTimes(1);

        fsElement = null;
        document.dispatchEvent(new Event('fullscreenchange'));
        expect(icon.classList.contains('fa-expand')).toBe(true);
        expect(icon.classList.contains('fa-compress')).toBe(false);
        expect(button.getAttribute('aria-label')).toBe('Fullscreen');

        delete document.exitFullscreen;
        delete document.fullscreenElement;
    });

    test('pinches and pans a fullscreen screen-share tile, then resets on exit', async () => {
        const {handlers} = await joinScreenShareRoom();
        handlers.trackSubscribed(
            {kind: 'video', source: 'screen_share', attach: () => document.createElement('video')},
            {source: 'screen_share'},
            {identity: 'citizens-audio-aaa-bbb', name: 'Alice'},
        );

        const tile = document.querySelector('.tw-screen-share-tile');
        const video = tile.querySelector('.tw-screen-share-video');
        Object.defineProperties(video, {
            clientWidth: {configurable: true, value: 500},
            clientHeight: {configurable: true, value: 300},
        });
        let fullscreenElement = tile;
        Object.defineProperty(document, 'fullscreenElement', {configurable: true, get: () => fullscreenElement});
        const pointer = (type, pointerId, clientX, clientY) => {
            const event = new Event(type, {bubbles: true, cancelable: true});
            Object.defineProperties(event, {
                pointerId: {value: pointerId},
                clientX: {value: clientX},
                clientY: {value: clientY},
            });
            tile.dispatchEvent(event);
        };

        pointer('pointerdown', 1, 100, 100);
        pointer('pointerdown', 2, 200, 100);
        pointer('pointermove', 2, 300, 100);
        expect(video.style.transform).toContain('scale(2)');

        pointer('pointerup', 1, 100, 100);
        pointer('pointermove', 2, 320, 100);
        expect(video.style.transform).toContain('translate(70px, 0px)');

        fullscreenElement = null;
        document.dispatchEvent(new Event('fullscreenchange'));
        expect(video.style.transform).toBe('');
        expect(tile.classList.contains('tw-screen-share-tile--zoomed')).toBe(false);
        delete document.fullscreenElement;
    });

    test('lists microphones in the device picker and persists the selection', async () => {
        document.documentElement.dataset.userId = 'devpick1';
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-device-dropdown" class="tw-d-none">
                <button id="global-citizens-audio-device" data-citizens-audio-device
                    data-label-default="System default microphone" data-label-unknown="Microphone"></button>
                <ul id="citizens-audio-device-menu" data-citizens-audio-device-menu></ul>
            </div>
            <div id="citizens-audio-tracks"></div>
        `;
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {
                enumerateDevices: jest.fn().mockResolvedValue([
                    {kind: 'audioinput', deviceId: 'mic-1', label: 'USB Microphone'},
                    {kind: 'audioinput', deviceId: 'mic-2', label: ''},
                    {kind: 'audioinput', deviceId: 'default', label: 'Default duplicate'},
                    {kind: 'audioinput', deviceId: '', label: ''},
                    {kind: 'videoinput', deviceId: 'cam-1', label: 'Camera'},
                ]),
                addEventListener: jest.fn(),
            },
        });

        loadCitizensList();
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(document.getElementById('citizens-audio-device-dropdown').classList.contains('tw-d-none')).toBe(false);
        const labels = Array.from(document.querySelectorAll('[data-citizens-audio-device-option]')).map((item) => item.textContent);
        expect(labels).toEqual(['System default microphone', 'USB Microphone', 'Microphone 2']);
        expect(document.querySelector('[data-citizens-audio-device-option]').classList.contains('tw-active')).toBe(true);

        document.querySelectorAll('[data-citizens-audio-device-option]')[1].click();
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(JSON.parse(window.localStorage.getItem('wikikracja:citizens-audio:device:devpick1'))).toEqual({id: 'mic-1', label: 'USB Microphone'});
        expect(document.querySelectorAll('[data-citizens-audio-device-option]')[1].classList.contains('tw-active')).toBe(true);

        document.querySelectorAll('[data-citizens-audio-device-option]')[0].click();
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(window.localStorage.getItem('wikikracja:citizens-audio:device:devpick1')).toBeNull();
        expect(document.querySelector('[data-citizens-audio-device-option]').classList.contains('tw-active')).toBe(true);
    });

    test('applies the stored microphone as an ideal capture constraint and remaps rotated ids by label', async () => {
        document.documentElement.dataset.userId = 'devpick2';
        const ownPresenceKey = 'b'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"
                data-quality-label-excellent="Very good connection" data-quality-label-good="Good connection"
                data-quality-label-degraded="Connection quality degraded" data-quality-label-poor="Poor connection"
                data-quality-label-lost="Connection lost" data-quality-label-unknown="Connection quality unknown"
                data-quality-loss-label="Incoming audio packet loss"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-device-dropdown" class="tw-d-none">
                <button id="global-citizens-audio-device" data-citizens-audio-device
                    data-label-default="System default microphone" data-label-unknown="Microphone"></button>
                <ul id="citizens-audio-device-menu" data-citizens-audio-device-menu></ul>
            </div>
            <div id="citizens-audio-tracks"></div>
        `;
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {
                enumerateDevices: jest.fn().mockResolvedValue([
                    {kind: 'audioinput', deviceId: 'mic-rotated', label: 'USB Microphone'},
                ]),
                addEventListener: jest.fn(),
            },
        });
        window.localStorage.setItem('wikikracja:citizens-audio:device:devpick2', JSON.stringify({id: 'mic-stale-id', label: 'USB Microphone'}));

        let room;
        class MockRoom {
            constructor(options) {
                this.options = options;
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined)};
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on() { return this; }
        }
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', presence_key: ownPresenceKey, muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {muted: body.muted, joined: body.joined === true},
        }));
        window.LivekitClient = {Room: MockRoom, RoomEvent: {}};

        loadCitizensList();
        for (let index = 0; index < 8; index++) await Promise.resolve();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();

        expect(room.options.audioCaptureDefaults.deviceId).toEqual({ideal: 'mic-rotated'});
        expect(JSON.parse(window.localStorage.getItem('wikikracja:citizens-audio:device:devpick2'))).toEqual({id: 'mic-rotated', label: 'USB Microphone'});
    });

    test('republishes the microphone when the device changes mid-call', async () => {
        document.documentElement.dataset.userId = 'devpick3';
        const ownPresenceKey = 'b'.repeat(32);
        document.body.innerHTML = `
            <button id="global-citizens-audio-join" data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"
                data-quality-label-excellent="Very good connection" data-quality-label-good="Good connection"
                data-quality-label-degraded="Connection quality degraded" data-quality-label-poor="Poor connection"
                data-quality-label-lost="Connection lost" data-quality-label-unknown="Connection quality unknown"
                data-quality-loss-label="Incoming audio packet loss"></button>
            <button id="global-citizens-audio-mute" data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                data-label-on="Microphone on" data-label-off="Microphone off"></button>
            <div id="citizens-audio-device-dropdown" class="tw-d-none">
                <button id="global-citizens-audio-device" data-citizens-audio-device
                    data-label-default="System default microphone" data-label-unknown="Microphone"></button>
                <ul id="citizens-audio-device-menu" data-citizens-audio-device-menu></ul>
            </div>
            <div id="citizens-audio-tracks"></div>
        `;
        Object.defineProperty(window.navigator, 'mediaDevices', {
            configurable: true,
            value: {
                enumerateDevices: jest.fn().mockResolvedValue([
                    {kind: 'audioinput', deviceId: 'mic-1', label: 'USB Microphone'},
                    {kind: 'audioinput', deviceId: 'mic-2', label: 'Headset Mic'},
                ]),
                addEventListener: jest.fn(),
            },
        });

        let room;
        const micTrack = {kind: 'audio', mediaStreamTrack: {}};
        const micPublication = {track: micTrack, source: 'microphone'};
        class MockRoom {
            constructor(options) {
                this.options = options;
                this.state = 'connected';
                this.remoteParticipants = new Map();
                this.localParticipant = {
                    setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined),
                    unpublishTrack: jest.fn().mockResolvedValue(undefined),
                    getTrackPublication: jest.fn(() => micPublication),
                };
                this.connect = jest.fn().mockResolvedValue(undefined);
                this.disconnect = jest.fn();
                room = this;
            }
            on() { return this; }
        }
        window.fetch = jest.fn()
            .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
            .mockResolvedValue({ok: true, json: async () => ({url: 'wss://voice.example.test', token: 'token', presence_key: ownPresenceKey, muted: true, preference_configured: true, disconnect_generation: 0})});
        global.fetch = window.fetch;
        window.apiFetch = jest.fn((url, {body}) => Promise.resolve({
            ok: true,
            json: async () => url.endsWith('/session/') ? {room_active: true, ready_account_count: 2} : {muted: body.muted, joined: body.joined === true},
        }));
        window.LivekitClient = {Room: MockRoom, RoomEvent: {}};

        loadCitizensList();
        for (let index = 0; index < 8; index++) await Promise.resolve();
        document.getElementById('global-citizens-audio-join').click();
        for (let index = 0; index < 24; index++) await Promise.resolve();
        await jest.advanceTimersByTimeAsync(1000);
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.options.audioCaptureDefaults.deviceId).toBeUndefined();

        document.dispatchEvent(new CustomEvent('wk:citizens-audio-mute', {detail: false}));
        for (let index = 0; index < 8; index++) await Promise.resolve();
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);

        document.querySelectorAll('[data-citizens-audio-device-option]')[1].click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(room.options.audioCaptureDefaults.deviceId).toEqual({ideal: 'mic-1'});
        expect(room.localParticipant.unpublishTrack).toHaveBeenCalledWith(micTrack, true);
        expect(room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
        expect(JSON.parse(window.localStorage.getItem('wikikracja:citizens-audio:device:devpick3'))).toEqual({id: 'mic-1', label: 'USB Microphone'});

        room.localParticipant.unpublishTrack.mockClear();
        document.querySelectorAll('[data-citizens-audio-device-option]')[0].click();
        for (let index = 0; index < 12; index++) await Promise.resolve();
        expect(room.options.audioCaptureDefaults.deviceId).toBeUndefined();
        expect(room.localParticipant.unpublishTrack).toHaveBeenCalledWith(micTrack, true);
        expect(window.localStorage.getItem('wikikracja:citizens-audio:device:devpick3')).toBeNull();
    });

    test('keeps the audio tracks container outside the body across boosted navigations', () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                aria-pressed="false">
                <i data-audio-room-on class="tw-d-none"></i>
                <i data-audio-room-off></i>
            </button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-sdk-url="https://cdn.example.test/livekit.js"
                aria-pressed="false">
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
`;
        loadCitizensList();

        const container = document.getElementById('citizens-audio-tracks');
        expect(container).not.toBeNull();
        expect(container.parentNode).toBe(document.documentElement);

        document.body.innerHTML = '<main>swapped page content</main>';
        expect(document.getElementById('citizens-audio-tracks')).toBe(container);
        expect(container.parentNode).toBe(document.documentElement);
    });

    test('creates the audio tracks container when the page does not render one', () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                aria-pressed="false">
                <i data-audio-room-on class="tw-d-none"></i>
                <i data-audio-room-off></i>
            </button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-sdk-url="https://cdn.example.test/livekit.js"
                aria-pressed="false">
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
`;
        loadCitizensList();

        const container = document.getElementById('citizens-audio-tracks');
        expect(container).not.toBeNull();
        expect(container.classList.contains('tw-hidden')).toBe(true);
        expect(container.parentNode).toBe(document.documentElement);
    });

    test('resumes paused audio playback when page content finishes loading', () => {
        document.body.innerHTML = `
            <button id="global-citizens-audio-join"
                data-citizens-audio-join
                data-preference-url="/obywatele/audio/preference/"
                data-session-url="/obywatele/audio/session/"
                data-leave-url="/obywatele/audio/leave/"
                aria-pressed="false">
                <i data-audio-room-on class="tw-d-none"></i>
                <i data-audio-room-off></i>
            </button>
            <button id="global-citizens-audio-mute"
                data-citizens-audio-mute
                data-token-url="/obywatele/audio/token/"
                data-preference-url="/obywatele/audio/preference/"
                data-sdk-url="https://cdn.example.test/livekit.js"
                aria-pressed="false">
                <i data-microphone-on class="tw-d-none"></i>
                <i data-microphone-off></i>
            </button>
`;
        loadCitizensList();

        const container = document.getElementById('citizens-audio-tracks');
        const audio = document.createElement('audio');
        audio.play = jest.fn().mockResolvedValue(undefined);
        container.appendChild(audio);

        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
        expect(audio.play).toHaveBeenCalledTimes(1);
    });

    describe('automatic floor control', () => {
        const nativeAudio = window.Audio;
        const flushPromises = async (count = 12) => {
            for (let index = 0; index < count; index++) await Promise.resolve();
        };

        const setupFloorRoom = async ({initiallySpeaking = false, tokenFloor = null} = {}) => {
            const ownPresenceKey = 'b'.repeat(32);
            const remotePresenceKey = 'a'.repeat(32);
            let vadSampleValue = initiallySpeaking ? 255 : 128;
            const audioCues = [];
            class MockAudioContext {
                constructor() {
                    this.state = 'running';
                    this.currentTime = 0;
                }
                resume() { return Promise.resolve(); }
                close() { return Promise.resolve(); }
                createMediaStreamSource() {
                    return {connect: jest.fn(), disconnect: jest.fn()};
                }
                createAnalyser() {
                    return {
                        fftSize: 512,
                        connect: jest.fn(),
                        disconnect: jest.fn(),
                        getByteTimeDomainData: (buffer) => buffer.fill(vadSampleValue),
                    };
                }
            }
            window.Audio = class MockAudio extends EventTarget {
                constructor(src) {
                    super();
                    this.src = src;
                    this.play = jest.fn().mockResolvedValue(undefined);
                    audioCues.push(this);
                }
            };
            window.AudioContext = MockAudioContext;
            document.body.innerHTML = `
                <button id="global-citizens-audio-join" data-citizens-audio-join
                    data-preference-url="/obywatele/audio/preference/" data-session-url="/obywatele/audio/session/"
                    data-leave-url="/obywatele/audio/leave/" data-join-label="Join" data-leave-label="Leave"
                    data-quality-label-excellent="Very good connection" data-quality-label-good="Good connection"
                    data-quality-label-degraded="Connection quality degraded" data-quality-label-poor="Poor connection"
                    data-quality-label-lost="Connection lost" data-quality-label-unknown="Connection quality unknown"
                    data-quality-loss-label="Incoming audio packet loss"></button>
                <button id="global-citizens-audio-mute" data-citizens-audio-mute
                    data-token-url="/obywatele/audio/token/" data-preference-url="/obywatele/audio/preference/"
                    data-floor-url="/obywatele/audio/floor/"
                    data-floor-blocked-cue-url="/static/obywatele/audio/floor_blocked.wav?v=3"
                    data-floor-available-cue-url="/static/obywatele/audio/floor_available.wav"
                    data-label-on="Microphone on" data-label-off="Microphone off"
                    data-microphone-floor-label="You have the floor"
                    data-microphone-blocked-label="Another participant is speaking; your microphone is temporarily blocked">
                    <i data-microphone-on class="tw-d-none"></i><i data-microphone-off></i>
                    <i data-microphone-floor class="tw-d-none"></i><i data-microphone-blocked class="tw-d-none"></i>
                </button>
                <div id="citizens-audio-tracks"></div>
            `;

            const mediaTrack = {readyState: 'live', muted: false, enabled: true, stop: jest.fn()};
            const localTrack = {kind: 'audio', mediaStreamTrack: mediaTrack, mediaStream: {getAudioTracks: () => [mediaTrack]}};
            const publication = {track: localTrack, source: 'microphone', kind: 'audio'};
            const handlers = {};
            let room;
            class MockRoom {
                constructor(options) {
                    this.options = options;
                    this.state = 'connected';
                    this.remoteParticipants = new Map();
                    this.localParticipant = {
                        connectionQuality: 'excellent',
                        setMicrophoneEnabled: jest.fn().mockResolvedValue(undefined),
                        getTrackPublication: jest.fn(() => publication),
                    };
                    this.connect = jest.fn().mockResolvedValue(undefined);
                    this.disconnect = jest.fn();
                    room = this;
                }
                on(event, callback) {
                    handlers[event] = callback;
                    return this;
                }
            }
            window.fetch = jest.fn()
                .mockResolvedValueOnce({ok: true, json: async () => ({disconnect_generation: 0})})
                .mockResolvedValue({
                    ok: true,
                    json: async () => ({
                        url: 'wss://voice.example.test',
                        token: 'token',
                        presence_key: ownPresenceKey,
                        muted: false,
                        preference_configured: true,
                        disconnect_generation: 0,
                        is_owner: true,
                        ...(tokenFloor ? {floor: tokenFloor} : {}),
                    }),
                });
            global.fetch = window.fetch;
            const floorPosts = [];
            let nextFloorUpdatedAt = 6000;
            window.apiFetch = jest.fn((url, options = {}) => {
                const body = options.body || {};
                if (url.endsWith('/floor/')) {
                    floorPosts.push(body);
                    return Promise.resolve({
                        ok: true,
                        json: async () => ({speaker_key: ownPresenceKey, expires_in_ms: 1000, updated_at: nextFloorUpdatedAt++, granted: true}),
                    });
                }
                return Promise.resolve({
                    ok: true,
                    json: async () => url.endsWith('/session/')
                        ? {room_active: true, ready_account_count: 2, is_owner: true}
                        : {muted: body.muted, preference_configured: true, joined: body.joined === true},
                });
            });
            window.LivekitClient = {
                Room: MockRoom,
                RoomEvent: {
                    TrackSubscribed: 'trackSubscribed',
                    TrackUnsubscribed: 'trackUnsubscribed',
                    ParticipantConnected: 'participantConnected',
                    ParticipantDisconnected: 'participantDisconnected',
                    ActiveSpeakersChanged: 'activeSpeakersChanged',
                    LocalTrackPublished: 'localTrackPublished',
                    LocalTrackUnpublished: 'localTrackUnpublished',
                    ConnectionQualityChanged: 'connectionQualityChanged',
                    Disconnected: 'disconnected',
                },
                Track: {Source: {Microphone: 'microphone'}},
            };
            const micEvents = [];
            document.addEventListener('wk:citizens-audio-mic', (event) => {
                micEvents.push(event.detail);
            });

            loadCitizensList();
            document.getElementById('global-citizens-audio-join').click();
            await flushPromises(24);
            await jest.advanceTimersByTimeAsync(1000);
            await flushPromises();

            return {
                ownPresenceKey,
                remotePresenceKey,
                room,
                handlers,
                floorPosts,
                audioCues,
                micEvents,
                mediaTrack,
                publication,
                setSpeaking(value) {
                    vadSampleValue = value ? 255 : 128;
                },
            };
        };

        afterEach(() => {
            delete window.AudioContext;
            window.Audio = nativeAudio;
        });

        test('claims the floor from local voice activity, heartbeats it and releases transcription after the grace period', async () => {
            const setup = await setupFloorRoom({initiallySpeaking: true});
            const muteButton = document.getElementById('global-citizens-audio-mute');

            await jest.advanceTimersByTimeAsync(100);
            await flushPromises();

            expect(setup.floorPosts.some((body) => body.speaking === true)).toBe(true);
            expect(muteButton.getAttribute('aria-label')).toBe('You have the floor');
            expect(muteButton.querySelector('[data-microphone-floor]').classList.contains('tw-d-none')).toBe(false);
            expect(muteButton.querySelector('[data-microphone-blocked]').classList.contains('tw-d-none')).toBe(true);
            expect(setup.micEvents.at(-1).active).toBe(true);
            expect(setup.micEvents.at(-1).track).toBe(setup.mediaTrack);

            const postsBeforeHeartbeat = setup.floorPosts.length;
            await jest.advanceTimersByTimeAsync(1000);
            await flushPromises();
            expect(setup.floorPosts.length).toBeGreaterThan(postsBeforeHeartbeat);

            setup.setSpeaking(false);
            await jest.advanceTimersByTimeAsync(400);
            await flushPromises();
            const postsAfterSilence = setup.floorPosts.length;
            expect(postsAfterSilence).toBeGreaterThan(postsBeforeHeartbeat);

            await jest.advanceTimersByTimeAsync(2100);
            await flushPromises();
            expect(muteButton.querySelector('[data-microphone-floor]').classList.contains('tw-d-none')).toBe(true);
            expect(muteButton.getAttribute('aria-label')).toBe('Microphone on');
            expect(setup.micEvents.at(-1).active).toBe(false);
        });

        test('applies the token floor snapshot before the initial microphone sync', async () => {
            const remotePresenceKey = 'a'.repeat(32);
            const setup = await setupFloorRoom({
                initiallySpeaking: false,
                tokenFloor: {speaker_key: remotePresenceKey, expires_in_ms: 3000, updated_at: 5000},
            });
            const muteButton = document.getElementById('global-citizens-audio-mute');

            expect(setup.room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
            expect(muteButton.getAttribute('aria-label')).toBe('Another participant is speaking; your microphone is temporarily blocked');
            expect(muteButton.querySelector('[data-microphone-blocked]').classList.contains('tw-d-none')).toBe(false);
        });

        test('creates an already-muted microphone publication for voice detection when joining mid-floor', async () => {
            const setup = await setupFloorRoom({initiallySpeaking: false});
            const createdMediaTrack = {readyState: 'live', muted: false, enabled: false, stop: jest.fn()};
            const createdTrack = {
                kind: 'audio',
                mediaStreamTrack: createdMediaTrack,
                mediaStream: {getAudioTracks: () => [createdMediaTrack]},
                mute: jest.fn().mockResolvedValue(undefined),
            };
            window.LivekitClient.createLocalAudioTrack = jest.fn().mockResolvedValue(createdTrack);
            setup.room.localParticipant.getTrackPublication.mockReturnValue(undefined);
            setup.room.localParticipant.publishTrack = jest.fn().mockImplementation(async () => {
                setup.room.localParticipant.getTrackPublication.mockReturnValue(setup.publication);
                return setup.publication;
            });

            document.dispatchEvent(new CustomEvent('wk:citizens-audio-floor', {
                detail: {speaker_key: setup.remotePresenceKey, expires_in_ms: 3000, updated_at: 5000},
            }));
            await flushPromises(20);

            expect(window.LivekitClient.createLocalAudioTrack).toHaveBeenCalledTimes(1);
            expect(createdTrack.mute).toHaveBeenCalledTimes(1);
            expect(setup.room.localParticipant.publishTrack).toHaveBeenCalledWith(createdTrack);
            expect(setup.room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
        });

        test('mutes an interrupter, plays bundled warning and availability cues only there, then lets them claim the floor', async () => {
            const setup = await setupFloorRoom({initiallySpeaking: false});
            const muteButton = document.getElementById('global-citizens-audio-mute');

            document.dispatchEvent(new CustomEvent('wk:citizens-audio-floor', {
                detail: {speaker_key: setup.remotePresenceKey, expires_in_ms: 3000, updated_at: 5000},
            }));
            await flushPromises();

            expect(setup.room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(false);
            expect(muteButton.getAttribute('aria-label')).toBe('Another participant is speaking; your microphone is temporarily blocked');
            expect(muteButton.querySelector('[data-microphone-blocked]').classList.contains('tw-d-none')).toBe(false);
            expect(muteButton.classList.contains('tw-btn-warning')).toBe(true);

            setup.setSpeaking(true);
            await jest.advanceTimersByTimeAsync(100);
            await flushPromises();

            expect(setup.floorPosts).toHaveLength(0);
            expect(setup.audioCues).toHaveLength(1);
            expect(setup.audioCues[0].src).toBe('/static/obywatele/audio/floor_blocked.wav?v=3');
            expect(setup.audioCues[0].volume).toBe(0.55);
            expect(setup.audioCues[0].play).toHaveBeenCalledTimes(1);
            setup.audioCues[0].dispatchEvent(new Event('ended'));
            await flushPromises();
            expect(setup.audioCues[0].play).toHaveBeenCalledTimes(2);

            setup.setSpeaking(false);
            await jest.advanceTimersByTimeAsync(400);
            await flushPromises();
            setup.setSpeaking(true);
            await jest.advanceTimersByTimeAsync(100);
            await flushPromises();

            expect(setup.audioCues).toHaveLength(1);
            expect(setup.audioCues[0].play).toHaveBeenCalledTimes(3);
            setup.audioCues[0].dispatchEvent(new Event('ended'));
            await flushPromises();
            expect(setup.audioCues[0].play).toHaveBeenCalledTimes(4);

            await jest.advanceTimersByTimeAsync(3000);
            await flushPromises();

            expect(setup.audioCues).toHaveLength(2);
            expect(setup.audioCues[1].src).toBe('/static/obywatele/audio/floor_available.wav');
            expect(setup.audioCues[1].play).toHaveBeenCalledTimes(1);
            expect(setup.floorPosts.some((body) => body.speaking === true)).toBe(true);
            expect(setup.room.localParticipant.setMicrophoneEnabled).toHaveBeenLastCalledWith(true);
            expect(muteButton.getAttribute('aria-label')).toBe('You have the floor');
            expect(setup.micEvents.at(-1).active).toBe(true);
        });
    });

});
