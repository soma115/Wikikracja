/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const APP_JS_PATH = path.join(__dirname, '..', 'app.js');
const realLocationDescriptor = Object.getOwnPropertyDescriptor(window, 'location');

function loadAppScript() {
    const src = fs.readFileSync(APP_JS_PATH, 'utf8');
    new Function(src)();
}

function mockWindowLocation(url) {
    const parsed = new URL(url);
    const locationMock = {
        href: parsed.href,
        origin: parsed.origin,
        protocol: parsed.protocol,
        host: parsed.host,
        hostname: parsed.hostname,
        pathname: parsed.pathname,
        search: parsed.search,
        hash: parsed.hash,
        assign: jest.fn(),
        replace: jest.fn(),
        reload: jest.fn(),
        toString() { return this.href; },
    };
    Object.defineProperty(window, 'location', {
        configurable: true,
        value: locationMock,
    });
    return locationMock;
}

function restoreWindowLocation() {
    Object.defineProperty(window, 'location', realLocationDescriptor);
}

function createActivityRow(isRead, isBookmarked) {
    document.body.innerHTML = `
        <span id="unread-count-badge">(2)</span>
        <span id="bookmark-count-badge" class="tw-d-none"></span>
        <div id="activity-list" data-activity-read-url="/mark-as-read/"
             data-activity-unread-url="/mark-unread/" data-activity-bookmark-url="/toggle-bookmark/">
            <div class="tw-feed-row${isRead ? '' : ' tw-unread-row'}" data-content-type="post" data-object-id="42">
                <div class="tw-feed-title${isRead ? '' : ' tw-font-semibold'}">
                    <a href="/post/42/" data-activity-open hx-boost="false">Test post</a>
                    <button type="button" class="tw-feed-toggle" data-action="bookmark"
                            data-bookmark-content-type="post" data-bookmark-object-id="42" data-is-bookmarked="${isBookmarked}"
                            data-add-title="Add bookmark" data-remove-title="Remove bookmark">
                        <i class="${isBookmarked ? 'fas' : 'far'} fa-star"></i>
                    </button>
                    <button type="button" class="tw-feed-toggle" data-action="read" data-is-read="${isRead}"
                            data-mark-read-title="Mark as read" data-mark-unread-title="Mark as unread">
                        <i class="fas ${isRead ? 'fa-eye-slash' : 'fa-eye'}"></i>
                    </button>
                </div>
                <div class="tw-feed-desc">Test preview</div>
            </div>
        </div>
    `;
    const row = document.querySelector('.tw-feed-row');
    const bookmark = row.querySelector('[data-action="bookmark"]');
    const read = row.querySelector('[data-action="read"]');
    return { row, link: row.querySelector('a'), bookmark, read, bookmarkIcon: bookmark.querySelector('i'), readIcon: read.querySelector('i') };
}

describe('activity feed interactions', () => {
    beforeAll(() => {
        loadAppScript();
    });

    beforeEach(() => {
        document.body.innerHTML = '';
        window.apiFetch = jest.fn(() => Promise.resolve({
            ok: true,
            json: () => Promise.resolve({ success: true, is_bookmarked: true }),
        }));
    });

    afterEach(() => {
        restoreWindowLocation();
        jest.restoreAllMocks();
        delete window.apiFetch;
        delete window.htmx;
    });

    test('an ordinary link click waits for the mark-read request before navigating', async () => {
        const { link } = createActivityRow(false, false);
        const navigate = jest.spyOn(window, 'wkNavigate').mockImplementation(() => {});
        let resolveRequest;
        window.apiFetch.mockReturnValue(new Promise(resolve => { resolveRequest = resolve; }));

        link.click();

        expect(window.apiFetch).toHaveBeenCalledWith('/mark-as-read/', {
            method: 'POST',
            body: new URLSearchParams({ content_type: 'post', object_id: '42' }),
        });
        expect(navigate).not.toHaveBeenCalled();
        resolveRequest({ ok: true });
        await new Promise(resolve => setTimeout(resolve, 0));
        expect(navigate).toHaveBeenCalledWith(link.href);
    });

    test('wkNavigate uses htmx for chat deep links preserving the hash', () => {
        const locationMock = mockWindowLocation('http://localhost/aktywnosc/');
        window.htmx = { ajax: jest.fn() };

        window.wkNavigate('/chat/#room_id=169&message_id=835');

        // Czat nawigowany jest przez swap <body> jak pozostałe strony — hash musi
        // trafić do pushowanego URL, bo routing pokoju aplikuje się po stronie klienta.
        expect(window.htmx.ajax).toHaveBeenCalledWith('GET', 'http://localhost/chat/#room_id=169&message_id=835', {
            target: 'body',
            swap: 'innerHTML',
            push: 'http://localhost/chat/#room_id=169&message_id=835',
        });
        expect(locationMock.assign).not.toHaveBeenCalled();
    });

    test('wkNavigate uses htmx for internal links', () => {
        const locationMock = mockWindowLocation('http://localhost/aktywnosc/');
        window.htmx = { ajax: jest.fn() };

        window.wkNavigate('/post/42/');

        expect(window.htmx.ajax).toHaveBeenCalledWith('GET', 'http://localhost/post/42/', {
            target: 'body',
            swap: 'innerHTML',
            push: 'http://localhost/post/42/',
        });
        expect(locationMock.assign).not.toHaveBeenCalled();
    });

    test.each([
        ['click', {ctrlKey: true}], ['click', {metaKey: true}],
        ['click', {shiftKey: true}], ['click', {altKey: true}],
        ['auxclick', {button: 1}],
    ])('lets the browser handle %s %o without marking read', (type, options) => {
        const { link } = createActivityRow(false, false);
        link.href = '#test-post';
        const event = new MouseEvent(type, {bubbles: true, cancelable: true, ...options});
        link.dispatchEvent(event);
        expect(event.defaultPrevented).toBe(false);
        expect(window.apiFetch).not.toHaveBeenCalled();
    });

    test('toggle read updates data attribute and icon', async () => {
        const jsonFn = jest.fn(() => Promise.resolve({ success: true }));
        window.apiFetch = jest.fn(() => Promise.resolve({ ok: true, json: jsonFn }));

        const { read, readIcon, row } = createActivityRow(false, false);
        read.click();

        await new Promise(resolve => setTimeout(resolve, 0));

        expect(window.apiFetch).toHaveBeenCalledWith('/mark-as-read/', expect.objectContaining({
            method: 'POST',
            body: expect.any(URLSearchParams),
        }));
        expect(jsonFn).toHaveBeenCalled();
        expect(read.getAttribute('data-is-read')).toBe('true');
        expect(readIcon.classList.contains('fa-eye-slash')).toBe(true);
        expect(row.classList.contains('tw-unread-row')).toBe(false);
        expect(document.getElementById('unread-count-badge').textContent).toBe('(1)');
    });

    test('toggle bookmark updates data attribute and icon', async () => {
        const { bookmark, bookmarkIcon } = createActivityRow(false, false);
        bookmark.click();

        await new Promise(resolve => setTimeout(resolve, 0));

        expect(window.apiFetch).toHaveBeenCalledTimes(1);
        expect(window.apiFetch).toHaveBeenCalledWith('/toggle-bookmark/', expect.objectContaining({
            method: 'POST',
            body: expect.any(URLSearchParams),
        }));
        expect(bookmark.getAttribute('data-is-bookmarked')).toBe('true');
        expect(bookmarkIcon.classList.contains('fas')).toBe(true);
        expect(bookmarkIcon.classList.contains('fa-star')).toBe(true);
        expect(bookmarkIcon.classList.contains('far')).toBe(false);
        expect(document.getElementById('bookmark-count-badge').textContent).toBe('(1)');
    });

    test('toggle bookmark posts an event-specific key when provided', async () => {
        const { bookmark } = createActivityRow(false, false);
        bookmark.setAttribute('data-bookmark-content-type', 'decision_argument');
        bookmark.setAttribute('data-bookmark-object-id', '99');
        bookmark.click();

        await new Promise(resolve => setTimeout(resolve, 0));

        const requestBody = window.apiFetch.mock.calls[0][1].body;
        expect(requestBody.get('content_type')).toBe('decision_argument');
        expect(requestBody.get('object_id')).toBe('99');
    });

    test('toggle bookmark removes bookmark and switches to empty star', async () => {
        window.apiFetch = jest.fn(() => Promise.resolve({
            ok: true,
            json: () => Promise.resolve({ success: true, is_bookmarked: false }),
        }));

        const { bookmark, bookmarkIcon } = createActivityRow(false, true);
        bookmark.click();

        await new Promise(resolve => setTimeout(resolve, 0));

        expect(bookmark.getAttribute('data-is-bookmarked')).toBe('false');
        expect(bookmarkIcon.classList.contains('far')).toBe(true);
        expect(bookmarkIcon.classList.contains('fa-star')).toBe(true);
        expect(bookmarkIcon.classList.contains('fas')).toBe(false);
    });
});
