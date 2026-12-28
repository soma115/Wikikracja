/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'meetings.js');
let documentListeners = [];

function loadMeetings(getSharedWebSocket) {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8')
        .replace(/^import \{ getSharedWebSocket \} from '..\/..\/chat\/js\/websocket-manager\.js';\s*/m, '');
    const originalAddEventListener = document.addEventListener;
    document.addEventListener = function (type, listener, options) {
        documentListeners.push([type, listener, options]);
        return originalAddEventListener.call(this, type, listener, options);
    };
    try {
        new Function('getSharedWebSocket', source)(getSharedWebSocket);
    } finally {
        document.addEventListener = originalAddEventListener;
    }
}

function jsonResponse(data, ok = true) {
    return Promise.resolve({
        ok,
        json: () => Promise.resolve(data),
    });
}

const PAGE_HTML = `
    <script data-topic-state-url="/meetings/api/topic/" data-topic-set-url="/meetings/api/topic/set/" data-topic-clear-url="/meetings/api/topic/clear/"></script>
    <div data-meetings-page>
        <div data-meeting-topic-empty></div>
        <div data-meeting-topic-current class="tw-d-none">
            <a href="#" data-meeting-topic-link><span data-meeting-topic-title></span></a>
            <span data-meeting-topic-set-by></span>
            <span data-meeting-topic-set-at></span>
        </div>
        <ul>
            <li data-meeting-topic-candidate data-task-id="1">
                <button type="button" data-meeting-topic-set data-task-id="1"
                    data-label-set="Discuss" data-label-clear="Stop" disabled>
                    <i data-meeting-topic-button-icon class="fa-microphone-lines"></i>
                    <span data-meeting-topic-button-label>Discuss</span>
                </button>
            </li>
            <li data-meeting-topic-candidate data-task-id="2">
                <button type="button" data-meeting-topic-set data-task-id="2"
                    data-label-set="Discuss" data-label-clear="Stop" disabled>
                    <i data-meeting-topic-button-icon class="fa-microphone-lines"></i>
                    <span data-meeting-topic-button-label>Discuss</span>
                </button>
            </li>
        </ul>
        <p data-meeting-topic-permission-hint></p>
    </div>
`;

const TOPIC = {
    task_id: 1,
    title: 'Discussed activity',
    url: '/tasks/1/',
    set_by_display_name: 'Jan Kowalski',
    set_at: '2026-12-23T10:00:00+00:00',
    version: 3,
};

describe('meetings topic UI', () => {
    let messageHandler;
    let ws;

    beforeEach(() => {
        documentListeners = [];
        window.wkOnReady = (callback) => callback();
        delete window.wkMeetingsInitialized;
        document.cookie = 'csrftoken=test-token';
        document.body.innerHTML = PAGE_HTML;
        messageHandler = null;
        ws = {
            subscribeMessages: (handler) => { messageHandler = handler; return () => {}; },
            subscribeConnection: () => () => {},
            isOpen: () => true,
            sendJson: jest.fn(),
        };
        window.fetch = jest.fn(() => jsonResponse({topic: null, can_change: false}));
    });

    afterEach(() => {
        documentListeners.forEach(([type, listener, options]) => document.removeEventListener(type, listener, options));
        jest.restoreAllMocks();
    });

    test('renders topic from REST state', async () => {
        window.fetch = jest.fn(() => jsonResponse({topic: TOPIC, can_change: true}));
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        expect(document.querySelector('[data-meeting-topic-title]').textContent).toBe('Discussed activity');
        expect(document.querySelector('[data-meeting-topic-set-by]').textContent).toBe('Jan Kowalski');
        expect(document.querySelector('[data-meeting-topic-link]').getAttribute('href')).toBe('/tasks/1/');
        expect(document.querySelector('[data-meeting-topic-empty]').classList.contains('tw-d-none')).toBe(true);
        expect(document.querySelector('[data-meeting-topic-current]').classList.contains('tw-d-none')).toBe(false);
        const currentRow = document.querySelector('[data-meeting-topic-candidate][data-task-id="1"]');
        expect(currentRow.classList.contains('tw-meeting-topic-active')).toBe(true);
    });

    test('empty topic renders the empty state', async () => {
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        expect(document.querySelector('[data-meeting-topic-empty]').classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelector('[data-meeting-topic-current]').classList.contains('tw-d-none')).toBe(true);
    });

    test('websocket broadcast updates the topic card', async () => {
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        messageHandler({meeting_topic_state: {topic: TOPIC}});
        expect(document.querySelector('[data-meeting-topic-title]').textContent).toBe('Discussed activity');
    });

    test('stale broadcasts are ignored by version', async () => {
        window.fetch = jest.fn(() => jsonResponse({topic: TOPIC, can_change: true}));
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        messageHandler({meeting_topic_state: {topic: {...TOPIC, title: 'Old topic', version: 2}}});
        expect(document.querySelector('[data-meeting-topic-title]').textContent).toBe('Discussed activity');
        messageHandler({meeting_topic_state: {topic: {...TOPIC, title: 'Newer topic', version: 4}}});
        expect(document.querySelector('[data-meeting-topic-title]').textContent).toBe('Newer topic');
    });

    test('user-controlled fields render as text, never HTML', async () => {
        const evil = {...TOPIC, title: '<img src=x onerror=alert(1)>', set_by_display_name: '<b>evil</b>'};
        window.fetch = jest.fn(() => jsonResponse({topic: evil, can_change: true}));
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        expect(document.querySelector('[data-meeting-topic-title]').innerHTML).not.toContain('<img');
        expect(document.querySelector('[data-meeting-topic-title]').textContent).toBe('<img src=x onerror=alert(1)>');
        expect(document.querySelector('[data-meeting-topic-set-by]').querySelector('b')).toBeNull();
    });

    test('buttons enable when participant can change topic', async () => {
        window.fetch = jest.fn(() => jsonResponse({topic: null, can_change: true}));
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const buttons = document.querySelectorAll('[data-meeting-topic-set]');
        expect(buttons[0].disabled).toBe(false);
        expect(buttons[1].disabled).toBe(false);
        expect(document.querySelector('[data-meeting-topic-permission-hint]').classList.contains('tw-d-none')).toBe(true);
    });

    test('hint visible and buttons disabled for non-participants', async () => {
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        const buttons = document.querySelectorAll('[data-meeting-topic-set]');
        expect(buttons[0].disabled).toBe(true);
        expect(document.querySelector('[data-meeting-topic-permission-hint]').classList.contains('tw-d-none')).toBe(false);
    });

    test('click posts the selected task and applies the response', async () => {
        window.fetch = jest.fn((url) => {
            if (String(url).includes('/set/')) return jsonResponse({topic: TOPIC, can_change: true});
            return jsonResponse({topic: null, can_change: true});
        });
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        document.querySelector('[data-meeting-topic-set][data-task-id="1"]').click();
        await Promise.resolve();
        await Promise.resolve();
        const calls = window.fetch.mock.calls.map((call) => String(call[0]));
        expect(calls.some((url) => url.includes('/set/'))).toBe(true);
        expect(document.querySelector('[data-meeting-topic-title]').textContent).toBe('Discussed activity');
    });

    test('the selected activity button toggles to clear and ignores older broadcasts after clearing', async () => {
        window.fetch = jest.fn((url) => {
            if (String(url).includes('/clear/')) return jsonResponse({topic: null, version: 4, can_change: true});
            return jsonResponse({topic: TOPIC, can_change: true});
        });
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();

        const topicButton = document.querySelector('[data-meeting-topic-set][data-task-id="1"]');
        expect(topicButton.disabled).toBe(false);
        expect(topicButton.querySelector('[data-meeting-topic-button-label]').textContent).toBe('Stop');
        expect(topicButton.getAttribute('aria-label')).toBe('Stop');
        topicButton.click();
        await Promise.resolve();
        await Promise.resolve();

        expect(window.fetch.mock.calls.some(([url]) => String(url).includes('/clear/'))).toBe(true);
        expect(document.querySelector('[data-meeting-topic-current]').classList.contains('tw-d-none')).toBe(true);
        expect(topicButton.querySelector('[data-meeting-topic-button-label]').textContent).toBe('Discuss');
        messageHandler({meeting_topic_state: {topic: TOPIC, version: 3}});
        expect(document.querySelector('[data-meeting-topic-current]').classList.contains('tw-d-none')).toBe(true);
    });

    test('failed set re-fetches state instead of corrupting the UI', async () => {
        window.fetch = jest.fn((url) => {
            if (String(url).includes('/set/')) return jsonResponse({error: 'not_a_participant'}, false);
            return jsonResponse({topic: null, can_change: false});
        });
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        document.querySelector('[data-meeting-topic-set][data-task-id="1"]').click();
        await Promise.resolve();
        await Promise.resolve();
        await Promise.resolve();
        expect(document.querySelector('[data-meeting-topic-current]').classList.contains('tw-d-none')).toBe(true);
    });

    test('join-state event triggers a state refetch', async () => {
        loadMeetings(() => ws);
        await Promise.resolve();
        await Promise.resolve();
        window.fetch.mockClear();
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-join-state', {detail: {joined: true}}));
        await Promise.resolve();
        expect(window.fetch).toHaveBeenCalled();
    });

    test('no crash without the meetings page mounted', async () => {
        document.body.innerHTML = '<script data-topic-state-url="/meetings/api/topic/" data-topic-set-url="/meetings/api/topic/set/"></script>';
        loadMeetings(() => ws);
        await Promise.resolve();
        messageHandler({meeting_topic_state: {topic: TOPIC}});
        // No assertions on DOM — the point is that nothing throws off-route.
    });
});
