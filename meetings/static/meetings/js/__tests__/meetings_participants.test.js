/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'meetings.js');

function loadMeetings(getSharedWebSocket) {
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

const PRESENCE_URL = '/meetings/api/presence/';

const PAGE_HTML = `
    <script data-topic-state-url="/meetings/api/topic/" data-topic-set-url="/meetings/api/topic/set/"></script>
    <div data-meetings-page>
        <div data-meeting-topic-empty></div>
        <div data-meeting-topic-current class="tw-d-none">
            <a href="#" data-meeting-topic-link><span data-meeting-topic-title></span></a>
        </div>
        <div data-meeting-participants-card
             data-label-you="you"
             data-label-floor="has the floor"
             data-label-mic-on="Microphone on"
             data-label-mic-off="Microphone off"
             data-label-mic-blocked="Microphone blocked"
             data-presence-url="${PRESENCE_URL}">
            <ul data-meeting-participants></ul>
            <p data-meeting-participants-empty>Nobody here.</p>
        </div>
    </div>
`;

const PARTICIPANTS = [
    {presence_key: 'b'.repeat(32), display_name: 'Bob Beta', microphone_enabled: true, is_floor: true, is_self: false},
    {presence_key: 'a'.repeat(32), display_name: 'Alice Alpha', microphone_enabled: true, is_floor: false, is_self: false},
    {presence_key: 'c'.repeat(32), display_name: 'Carol Gamma', microphone_enabled: false, is_floor: false, is_self: true},
];

function mockFetch(participants) {
    window.fetch = jest.fn((url) => {
        if (String(url).includes(PRESENCE_URL)) return jsonResponse({participants});
        return jsonResponse({topic: null, can_change: false});
    });
}

async function flush() {
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();
}

describe('meetings participants panel', () => {
    let ws;

    beforeEach(() => {
        window.wkOnReady = (callback) => callback();
        delete window.wkMeetingsInitialized;
        document.cookie = 'csrftoken=test-token';
        document.body.innerHTML = PAGE_HTML;
        ws = {
            subscribeMessages: () => () => {},
            subscribeConnection: () => () => {},
            isOpen: () => true,
            sendJson: jest.fn(),
        };
        mockFetch([]);
    });

    afterEach(() => {
        jest.restoreAllMocks();
    });

    test('renders participant names with microphone state icons', async () => {
        mockFetch(PARTICIPANTS);
        loadMeetings(() => ws);
        await flush();
        const rows = document.querySelectorAll('[data-meeting-participants] li');
        expect(rows).toHaveLength(3);
        expect(rows[0].textContent).toContain('Bob Beta');
        expect(rows[1].textContent).toContain('Alice Alpha');
        expect(rows[2].textContent).toContain('Carol Gamma');
        // Floor owner: mic-lines icon; blocked unmuted: mic-lines-slash; listener: muted mic.
        expect(rows[0].querySelector('i').classList.contains('fa-microphone-lines')).toBe(true);
        expect(rows[1].querySelector('i').classList.contains('fa-microphone-lines-slash')).toBe(true);
        expect(rows[2].querySelector('i').classList.contains('fa-microphone-slash')).toBe(true);
    });

    test('floor owner row is highlighted and carries the floor badge', async () => {
        mockFetch(PARTICIPANTS);
        loadMeetings(() => ws);
        await flush();
        const rows = document.querySelectorAll('[data-meeting-participants] li');
        expect(rows[0].classList.contains('tw-meeting-participant-floor')).toBe(true);
        const badge = rows[0].querySelector('.tw-badge');
        expect(badge).not.toBeNull();
        expect(badge.textContent).toBe('has the floor');
        expect(rows[1].classList.contains('tw-meeting-participant-floor')).toBe(false);
        expect(rows[1].querySelector('.tw-badge')).toBeNull();
    });

    test('unmuted participant blocked by another floor owner shows the blocked visual', async () => {
        mockFetch(PARTICIPANTS);
        loadMeetings(() => ws);
        await flush();
        const rows = document.querySelectorAll('[data-meeting-participants] li');
        const blockedIcon = rows[1].querySelector('i');
        expect(blockedIcon.classList.contains('fa-microphone-lines-slash')).toBe(true);
        expect(blockedIcon.classList.contains('tw-text-warning')).toBe(true);
        expect(blockedIcon.getAttribute('title')).toBe('Microphone blocked');
    });

    test('unmuted participant is not blocked when nobody has the floor', async () => {
        mockFetch(PARTICIPANTS.map((p) => ({...p, is_floor: false})));
        loadMeetings(() => ws);
        await flush();
        const rows = document.querySelectorAll('[data-meeting-participants] li');
        expect(rows[1].querySelector('i').classList.contains('fa-microphone')).toBe(true);
        expect(rows[1].querySelector('i').classList.contains('tw-text-success')).toBe(true);
    });

    test('self is marked with the localized you label', async () => {
        mockFetch(PARTICIPANTS);
        loadMeetings(() => ws);
        await flush();
        const rows = document.querySelectorAll('[data-meeting-participants] li');
        expect(rows[2].textContent).toContain('(you)');
        expect(rows[0].textContent).not.toContain('(you)');
    });

    test('empty state toggles with the participant list', async () => {
        loadMeetings(() => ws);
        await flush();
        expect(document.querySelector('[data-meeting-participants-empty]').classList.contains('tw-d-none')).toBe(false);
    });

    test('empty state hides when participants are present', async () => {
        mockFetch(PARTICIPANTS);
        loadMeetings(() => ws);
        await flush();
        expect(document.querySelector('[data-meeting-participants-empty]').classList.contains('tw-d-none')).toBe(true);
    });

    test('display names render as text, never HTML', async () => {
        mockFetch([{presence_key: 'a'.repeat(32), display_name: '<img src=x onerror=alert(1)>', microphone_enabled: false, is_floor: false, is_self: false}]);
        loadMeetings(() => ws);
        await flush();
        const row = document.querySelector('[data-meeting-participants] li');
        expect(row.innerHTML).not.toContain('<img');
        expect(row.textContent).toContain('<img src=x onerror=alert(1)>');
    });

    test('presence events trigger a coalesced refetch', async () => {
        // The test harness re-evaluates the module per test, so listeners accumulate
        // on the shared document — count deltas, not absolutes: a burst of two events
        // must fetch no more than a single event does.
        jest.useFakeTimers();
        try {
            loadMeetings(() => ws);
            await flush();
            const presenceCalls = () => window.fetch.mock.calls.filter((call) => String(call[0]).includes(PRESENCE_URL)).length;
            const baseline = presenceCalls();
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {detail: {}}));
            jest.advanceTimersByTime(400);
            await flush();
            const perBurst = presenceCalls() - baseline;
            expect(perBurst).toBeGreaterThan(0);
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {detail: {}}));
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-floor', {detail: {}}));
            jest.advanceTimersByTime(400);
            await flush();
            const countAfterBurst = presenceCalls();
            // Two events inside the debounce window collapse: the burst costs exactly
            // as much as a single event, not twice as much.
            expect(countAfterBurst - baseline - perBurst).toBe(perBurst);
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {detail: {}}));
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-floor', {detail: {}}));
            jest.advanceTimersByTime(400);
            await flush();
            // And the second burst is not queued behind the first.
            expect(presenceCalls() - countAfterBurst).toBe(perBurst);
        } finally {
            jest.useRealTimers();
        }
    });

    test('without the meetings page nothing is fetched or rendered', async () => {
        document.body.innerHTML = '<script data-topic-state-url="/x" data-topic-set-url="/y"></script>';
        loadMeetings(() => ws);
        await flush();
        const calls = window.fetch.mock.calls.filter((call) => String(call[0]).includes(PRESENCE_URL));
        expect(calls).toHaveLength(0);
    });
});
