/**
 * @jest-environment jsdom
 *
 * Testy lifecycle pełnej strony czatu (mount/unmount przy swapach <body>):
 *   - mount przy pojawieniu się .tw-chat-rooms — nowa instancja WsApi, auto-join,
 *   - unmount przy zniknięciu — leave do serwera, dispose subskrypcji,
 *   - remount — nowa instancja WsApi i ponowny join (ostatnio używany pokój),
 *   - higiena listenerów window/document — brak kumulacji po cyklach mount/unmount,
 *   - unmount w trakcie joinu — leave kompensujący po rozwiązaniu joinu.
 *
 * Wzorzec eval-source jak transcription.test.js: prawdziwy kod chat.js jest
 * wczytywany z dysku, pozbawiany importów/eksportów i ewaluowany z zależnościami
 * wstrzykniętymi jako parametry. NIE kopiujemy logiki 1:1 — testuje się realny moduł.
 *
 * Izolacja testów: każdy test ewaluuje moduł na współdzielonym dokumencie jsdom,
 * więc rejestracja MutationObservera jest w harnessie podmieniana na wersję
 * zapisującą obserwery w window.__chatTestObservers — afterEach odmontowuje
 * i rozłącza obserwery z poprzednich evaluacji.
 */
const fs = require('fs');
const path = require('path');

const CHAT_SOURCE_PATH = path.join(__dirname, '..', 'chat.js');

const OBSERVER_REGISTRATION = 'new MutationObserver(syncChatPageMountState).observe(document.body, { childList: true, subtree: true });';
const OBSERVER_REGISTRATION_TESTABLE =
    'window.__chatTestObservers = window.__chatTestObservers || [];' +
    'const __testObserver = new MutationObserver(syncChatPageMountState);' +
    'window.__chatTestObservers.push(__testObserver);' +
    '__testObserver.observe(document.body, { childList: true, subtree: true });';

function loadChatSource() {
    const source = fs.readFileSync(CHAT_SOURCE_PATH, 'utf8');
    if (!source.includes(OBSERVER_REGISTRATION)) {
        throw new Error('Nie znaleziono linii rejestracji observera w chat.js — harness wymaga aktualizacji');
    }
    return source
        .replace(OBSERVER_REGISTRATION, OBSERVER_REGISTRATION_TESTABLE)
        .replace(/^import[\s\S]*?from '\.\/[^']+';\s*/gm, '')
        .replace(/^export \{[^}]*\};\s*/gm, '')
        .replace(/^export async function /gm, 'async function ')
        .replace(/^export function /gm, 'function ');
}

function makeWsApiClass(registry, control) {
    return class MockWsApi {
        constructor() {
            this.socketMessageHandler = null;
            this.wsOnConnect = null;
            this.wsOnReconnect = null;
            this.wsOnDisconnect = null;
            this.sent = [];
            this.disposed = false;
            this.joinResponse = {
                title: 'Room', public: true, notifications: false,
                can_post: true, source_app: '', source_url: null,
            };
            registry.push(this);
        }
        isConnected() { return true; }
        sendJson(obj) { this.sent.push(obj); }
        sendJsonAsync(obj) {
            this.sent.push(obj);
            return Promise.resolve({});
        }
        joinRoom(room_id) {
            this.sent.push({ command: 'join', room_id });
            if (control.hangJoins) {
                return new Promise(resolve => { this.resolveJoin = resolve; });
            }
            return Promise.resolve(this.joinResponse);
        }
        leaveRoom(room_id) {
            this.sent.push({ command: 'leave', room_id });
            return Promise.resolve({});
        }
        seenRoom() {}
        getOnlineUsers() { return Promise.resolve({ online_data: [] }); }
        getNotificationData() { return Promise.resolve({ rooms: [] }); }
        dispose() { this.disposed = true; }
    };
}

function makeDomApiClass() {
    return class DomApiStub {
        constructor() {
            return new Proxy(this, {
                get(target, prop) {
                    if (prop in target) return target[prop];
                    return () => null;
                },
            });
        }
    };
}

/**
 * Ewaluuje prawdziwe źródło chat.js z wstrzykniętymi zależnościami.
 * control.hangJoins=true zawiesza joinRoom do ręcznego resolveJoin.
 */
function evalChatModule() {
    const wsRegistry = [];
    const control = { hangJoins: false };
    const source = loadChatSource();
    const params = {
        coreClearReplyTarget: () => null,
        coreSetReplyTarget: () => {},
        fitReactionPickerLabel: () => {},
        initMentionSuggestion: () => {},
        updateReactionUI: () => {},
        voteButtonTitle: (label) => label,
        DomApi: makeDomApiClass(),
        MessageHistory: () => '',
        $: (sel, ctx) => (ctx || document).querySelector(sel),
        $$: (sel, ctx) => Array.from((ctx || document).querySelectorAll(sel)),
        _: (s) => s,
        dateBannerHtml: () => '',
        formatDate: () => '',
        formatDateTime: () => '',
        Lock: class {
            constructor() {
                let locked = false;
                const waiters = [];
                this.locked = () => locked;
                this.lock = () => { locked = true; };
                this.unlock = () => {
                    locked = false;
                    waiters.splice(0).forEach(resolve => resolve());
                };
                this.wait = () => new Promise(resolve => waiters.push(resolve));
            }
        },
        mobileMedia: {
            matches: false,
            added: [],
            removed: [],
            addEventListener(type, fn) { this.added.push([type, fn]); },
            removeEventListener(type, fn) { this.removed.push([type, fn]); },
        },
        parseParms: (str) => Object.fromEntries(new URLSearchParams(str)),
        WsApi: makeWsApiClass(wsRegistry, control),
    };
    const names = Object.keys(params);
    const values = names.map(n => params[n]);
    new Function(...names, source)(...values);
    return { wsRegistry, control, mobileMedia: params.mobileMedia };
}

function chatFixture(...roomIds) {
    const links = roomIds.map(id =>
        `<a class="tw-room-link" data-room-id="${id}" data-room-type="public">
            <span class="tw-room-name">Room ${id}</span>
        </a>`).join('');
    return `<div class="tw-chat-rooms">
        <div class="tw-chat-root-messages"></div>
        <div id="room-list"><div class="tw-room-list-groups">${links}</div></div>
        <button id="unread-filter-btn"></button>
        <button id="sort-activity-btn"></button>
    </div>`;
}

/** flush mikrotasków i makrotasków — MutationObserver + łańcuchy awaitów. */
async function flush(times = 6) {
    for (let i = 0; i < times; i++) {
        await new Promise(resolve => setTimeout(resolve, 0));
    }
}

describe('chat page lifecycle (mount/unmount przy swapach)', () => {
    beforeEach(() => {
        document.body.innerHTML = '';
        localStorage.clear();
        history.replaceState(null, '', '/chat/');
    });

    afterEach(async () => {
        // Odmontowanie wszystkich żywych instancji modułu (z tej i poprzednich
        // evaluacji) — ich window listenery muszą zostać zdjęte przed kolejnym
        // testem. Potem rozłączenie obserwerów, żeby stare evaluacje nie
        // mountowały równolegle z bieżącą.
        document.body.innerHTML = '';
        await flush();
        (window.__chatTestObservers || []).forEach(o => o.disconnect());
        window.__chatTestObservers = [];
        delete window.updateUnreadFilter;
    });

    test('mount przy pojawieniu się DOM czatu tworzy WsApi i auto-joinuje pokój', async () => {
        const { wsRegistry } = evalChatModule();
        expect(wsRegistry.length).toBe(0);

        document.body.innerHTML = chatFixture(5);
        await flush();

        expect(wsRegistry.length).toBe(1);
        const joins = wsRegistry[0].sent.filter(o => o.command === 'join');
        expect(joins.length).toBe(1);
        expect(joins[0].room_id).toBe(5);
    });

    test('unmount wysyła leave dla dołączonego pokoju i robi dispose subskrypcji', async () => {
        const { wsRegistry } = evalChatModule();
        document.body.innerHTML = chatFixture(5);
        await flush();
        expect(wsRegistry.length).toBe(1);

        document.body.innerHTML = '<div>inna strona</div>';
        await flush();

        const instance = wsRegistry[0];
        const leaves = instance.sent.filter(o => o.command === 'leave');
        expect(leaves.length).toBe(1);
        expect(leaves[0].room_id).toBe(5);
        expect(instance.disposed).toBe(true);
    });

    test('remount tworzy nową instancję WsApi i rejoinuje ostatnio używany pokój', async () => {
        const { wsRegistry } = evalChatModule();
        document.body.innerHTML = chatFixture(5, 7);
        await flush();
        expect(wsRegistry[0].sent.filter(o => o.command === 'join')[0].room_id).toBe(5);

        document.body.innerHTML = '<div>inna strona</div>';
        await flush();

        // Powrót na czat świeżym URL bez hasha — auto-join wybiera ostatnio
        // używany pokój (localStorage przetrwał, bo to ten sam realm przeglądarki).
        history.replaceState(null, '', '/chat/');
        document.body.innerHTML = chatFixture(5, 7);
        await flush();

        expect(wsRegistry.length).toBe(2);
        const rejoins = wsRegistry[1].sent.filter(o => o.command === 'join');
        expect(rejoins.length).toBe(1);
        expect(rejoins[0].room_id).toBe(5);
    });

    test('remount z hashem deep-linku joinuje pokój wskazany w URL', async () => {
        const { wsRegistry } = evalChatModule();
        history.replaceState(null, '', '/chat/#room_id=7');
        document.body.innerHTML = chatFixture(5, 7);
        await flush();

        expect(wsRegistry.length).toBe(1);
        const joins = wsRegistry[0].sent.filter(o => o.command === 'join');
        expect(joins.length).toBe(1);
        expect(joins[0].room_id).toBe(7);
    });

    test('listenery window/media nie kumulują się po cyklach mount/unmount', async () => {
        const added = [];
        const removed = [];
        const origAdd = window.addEventListener.bind(window);
        const origRemove = window.removeEventListener.bind(window);
        window.addEventListener = (type, fn, opts) => { added.push(type); return origAdd(type, fn, opts); };
        window.removeEventListener = (type, fn, opts) => { removed.push(type); return origRemove(type, fn, opts); };

        try {
            const { mobileMedia } = evalChatModule();
            for (let cycle = 0; cycle < 3; cycle++) {
                document.body.innerHTML = chatFixture(5);
                await flush();
                document.body.innerHTML = '<div>inne</div>';
                await flush();
            }
            const count = (arr, type) => arr.filter(t => t === type).length;
            expect(count(added, 'popstate')).toBe(3);
            expect(count(removed, 'popstate')).toBe(3);
            expect(count(added, 'hashchange')).toBe(3);
            expect(count(removed, 'hashchange')).toBe(3);
            expect(count(added, 'offline')).toBe(count(removed, 'offline'));
            // mobileMedia change listener — symetryczny add/remove per mount
            expect(mobileMedia.added.length).toBe(3);
            expect(mobileMedia.removed.length).toBe(3);
        } finally {
            window.addEventListener = origAdd;
            window.removeEventListener = origRemove;
        }
    });

    test('unmount w trakcie joinu — leave kompensujący po rozwiązaniu joinu', async () => {
        const { wsRegistry, control } = evalChatModule();
        control.hangJoins = true;
        document.body.innerHTML = chatFixture(5);
        await flush();

        expect(wsRegistry.length).toBe(1);
        const instance = wsRegistry[0];
        expect(instance.sent.filter(o => o.command === 'join').length).toBe(1);
        expect(instance.resolveJoin).toBeDefined();

        // Unmount zanim join się rozwiąże — CurrentRoomId nie jest jeszcze
        // ustawiony, więc sam unmount nie ma czego opuścić.
        document.body.innerHTML = '<div>inna strona</div>';
        await flush();
        expect(instance.sent.filter(o => o.command === 'leave').length).toBe(0);

        // Join dociera do serwera po unmount — continuation musi wykryć zmianę
        // generacji mountu i wysłać leave kompensujący (fire-and-forget).
        instance.resolveJoin(instance.joinResponse);
        await flush();

        const leaves = instance.sent.filter(o => o.command === 'leave');
        expect(leaves.length).toBe(1);
        expect(leaves[0].room_id).toBe(5);
        expect(instance.disposed).toBe(true);
    });

    test('brak DOM czatu przy evaluacji — żadna instancja WsApi nie powstaje', async () => {
        const { wsRegistry } = evalChatModule();
        document.body.innerHTML = '<div>zwykła strona</div>';
        await flush();
        expect(wsRegistry.length).toBe(0);
    });
});
