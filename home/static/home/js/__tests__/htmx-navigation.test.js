/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'htmx-navigation.js');
const realLocationDescriptor = Object.getOwnPropertyDescriptor(window, 'location');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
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

describe('htmx navigation bootstrap', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    afterEach(() => {
        restoreWindowLocation();
        document.documentElement.removeAttribute('data-prefs-scope');
        document.body.className = '';
        document.body.setAttribute('hx-boost', 'true');
        delete window.htmx;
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

    test('cancels a boosted swap when the next page loses the global audio controls', () => {
        const locationMock = mockWindowLocation('http://localhost/current/');
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});
        const event = new CustomEvent('htmx:beforeSwap', {
            detail: {
                target: document.body,
                xhr: {
                    responseText: '<html><body><main>Next page</main></body></html>',
                    responseURL: 'http://localhost/next/',
                },
            },
        });

        document.dispatchEvent(event);

        expect(event.detail.shouldSwap).toBe(false);
        expect(locationMock.assign).toHaveBeenCalledWith('http://localhost/next/');
        expect(warn).toHaveBeenCalledWith(
            'htmx boost fallback: full reload because the next page lacks persistent audio controls',
            {path: 'http://localhost/next/', hasJoin: false, hasMute: false},
        );
        warn.mockRestore();
    });

    test('copies root and body contracts after a boosted swap and emits the page lifecycle event', () => {
        const event = new CustomEvent('htmx:beforeSwap', {
            detail: {
                target: document.body,
                xhr: {
                    responseText: '<html data-prefs-scope="tasks" data-user-id="7"><body class="next-body" hx-boost="false"><div id="global-citizens-audio-join"></div><div id="global-citizens-audio-mute"></div></body></html>',
                    responseURL: 'http://localhost/tasks/',
                },
            },
        });
        document.dispatchEvent(event);
        const lifecycle = jest.fn();
        document.addEventListener('wk:page-content-loaded', lifecycle, {once: true});

        document.dispatchEvent(new CustomEvent('htmx:afterSettle', {detail: {target: document.body}}));

        expect(document.documentElement.dataset.prefsScope).toBe('tasks');
        expect(document.documentElement.dataset.userId).toBe('7');
        expect(document.body.className).toBe('next-body');
        expect(document.body.getAttribute('hx-boost')).toBe('false');
        expect(lifecycle).toHaveBeenCalledTimes(1);
    });
});
