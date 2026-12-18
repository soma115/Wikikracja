/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const APP_JS_PATH = path.join(__dirname, '..', 'app.js');

function loadAppScript() {
    const src = fs.readFileSync(APP_JS_PATH, 'utf8');
    const run = new Function(src);
    run();
}

describe('PagePrefs patchSidebarLinks', () => {
    beforeAll(() => {
        loadAppScript();
    });

    beforeEach(() => {
        document.body.innerHTML = '';
        document.documentElement.removeAttribute('data-prefs-scope');
        document.documentElement.removeAttribute('data-prefs-tab');
        if (typeof localStorage !== 'undefined') localStorage.clear();
    });

    afterEach(() => {
        jest.restoreAllMocks();
        document.documentElement.removeAttribute('data-prefs-scope');
    });

    test('migrates legacy filters to lastUrl and applies it to sidebar links', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:obywatele', JSON.stringify({ filters: '?aktywnosc=online&sort=last_name' }));
        document.body.innerHTML = '<a id="citizens-link" href="/obywatele/" data-prefs-link-scope="obywatele" data-prefs-base-href="/obywatele/">Citizens</a>';
        window.PagePrefs.patchSidebarLinks();
        const link = document.getElementById('citizens-link');
        expect(link.getAttribute('href')).toBe('/obywatele/?aktywnosc=online&sort=last_name');
        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:obywatele') || '{}');
        expect(data.lastUrl).toBe('/obywatele/?aktywnosc=online&sort=last_name');
        expect(data.filters).toBeUndefined();
    });

    test('keeps native history methods when PagePrefs initializes', () => {
        if (typeof localStorage === 'undefined') return;
        const nativePushState = history.pushState;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        document.body.innerHTML = '<div data-view-container></div>';

        window.PagePrefs.init();

        const initializedPushState = history.pushState;
        history.pushState = nativePushState;
        expect(initializedPushState).toBe(nativePushState);
    });

    test('does not replace a query-bearing base link with legacy filters', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:tasks', JSON.stringify({ filters: '?tab=awaiting&category=1' }));
        document.body.innerHTML = '<a id="tasks-link" href="/tasks/?tab=mine" data-prefs-link-scope="tasks" data-prefs-base-href="/tasks/?tab=mine">Tasks</a>';
        window.PagePrefs.patchSidebarLinks();
        const link = document.getElementById('tasks-link');
        expect(link.getAttribute('href')).toBe('/tasks/?tab=mine');
        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:tasks') || '{}');
        expect(data.lastUrl).toBeUndefined();
        expect(data.filters).toBeUndefined();
    });

    test('leaves base href unchanged when no saved filters', () => {
        if (typeof localStorage === 'undefined') return;
        document.body.innerHTML = '<a id="tasks-link" href="/tasks/" data-prefs-link-scope="tasks" data-prefs-base-href="/tasks/">Tasks</a>';
        window.PagePrefs.patchSidebarLinks();
        const link = document.getElementById('tasks-link');
        expect(link.getAttribute('href')).toBe('/tasks/');
    });

    test('ignores non-object preference values', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:tasks', 'null');
        document.body.innerHTML = '<a id="tasks-link" href="/tasks/" data-prefs-link-scope="tasks" data-prefs-base-href="/tasks/">Tasks</a>';

        expect(() => window.PagePrefs.patchSidebarLinks()).not.toThrow();
        expect(document.getElementById('tasks-link').getAttribute('href')).toBe('/tasks/');
    });

    test('migrates legacy filters for a glosowania subpage scope', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:glosowania:approved', JSON.stringify({ filters: '?category=3&sort=newest' }));
        document.body.innerHTML = '<a id="votings-link" href="/glosowania/approved/" data-prefs-link-scope="glosowania:approved" data-prefs-base-href="/glosowania/approved/">Votings</a>';
        window.PagePrefs.patchSidebarLinks();
        const link = document.getElementById('votings-link');
        expect(link.getAttribute('href')).toBe('/glosowania/approved/?category=3&sort=newest');
        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:glosowania:approved') || '{}');
        expect(data.lastUrl).toBe('/glosowania/approved/?category=3&sort=newest');
        expect(data.filters).toBeUndefined();
    });

    test('uses saved lastUrl for the last selected stepper tab', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:glosowania', JSON.stringify({ lastUrl: '/glosowania/discussion/?sort=date' }));
        document.body.innerHTML = '<a id="votings-link" href="/glosowania/proposition/" data-prefs-link-scope="glosowania" data-prefs-base-href="/glosowania/proposition/">Votings</a>';
        window.PagePrefs.patchSidebarLinks();
        const link = document.getElementById('votings-link');
        expect(link.getAttribute('href')).toBe('/glosowania/discussion/?sort=date');
    });

    test('ignores a saved lastUrl that belongs to another module', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:glosowania', JSON.stringify({ lastUrl: '/bookkeeping/transaction/' }));
        document.body.innerHTML = '<a id="votings-link" href="/glosowania/proposition/" data-prefs-link-scope="glosowania" data-prefs-base-href="/glosowania/proposition/">Votings</a>';

        window.PagePrefs.patchSidebarLinks();

        expect(document.getElementById('votings-link').getAttribute('href')).toBe('/glosowania/proposition/');
    });

    test('restores assets as a valid citizens stepper tab', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:obywatele', JSON.stringify({ lastUrl: '/obywatele/assets/' }));
        document.body.innerHTML = '<a id="citizens-link" href="/obywatele/" data-prefs-link-scope="obywatele" data-prefs-base-href="/obywatele/">Citizens</a>';
        window.PagePrefs.patchSidebarLinks();
        const link = document.getElementById('citizens-link');
        expect(link.getAttribute('href')).toBe('/obywatele/assets/');
    });

    test('restores full saved URLs independently for each stepper tab', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        localStorage.setItem('wikikracja:prefs:board', JSON.stringify({
            tabUrls: {
                internal: '/board/?tab=internal&category=2',
                public: '/board/?tab=public&sort=date&order=desc',
            },
        }));
        document.body.innerHTML = `
            <a id="internal" href="/board/?tab=internal" data-prefs-tab="internal">Internal</a>
            <a id="public" href="/board/?tab=public" data-prefs-tab="public">Public</a>
        `;

        window.PagePrefs.init();

        expect(document.getElementById('internal').getAttribute('href')).toBe('/board/?tab=internal&category=2');
        expect(document.getElementById('public').getAttribute('href')).toBe('/board/?tab=public&sort=date&order=desc');
    });

    test('migrates legacy filter queries into tabUrls and removes the old map', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        localStorage.setItem('wikikracja:prefs:board', JSON.stringify({
            filtersByTab: {
                internal: '?tab=internal&category=2',
                public: '?tab=public&sort=date&order=desc',
            },
        }));
        document.body.innerHTML = `
            <a id="internal" href="/board/?tab=internal" data-prefs-tab="internal">Internal</a>
            <a id="public" href="/board/?tab=public" data-prefs-tab="public">Public</a>
        `;

        window.PagePrefs.init();

        expect(document.getElementById('internal').getAttribute('href')).toBe('/board/?tab=internal&category=2');
        expect(document.getElementById('public').getAttribute('href')).toBe('/board/?tab=public&sort=date&order=desc');
        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:board') || '{}');
        expect(data.tabUrls).toEqual({
            internal: '/board/?tab=internal&category=2',
            public: '/board/?tab=public&sort=date&order=desc',
        });
        expect(data.filtersByTab).toBeUndefined();
    });

    test('migrates legacy filters on the current page to lastUrl', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        localStorage.setItem('wikikracja:prefs:board', JSON.stringify({ filters: '?category=2' }));
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/board/',
            search: '',
            origin: 'http://localhost',
            href: 'http://localhost/board/',
        });

        window.PagePrefs.init();

        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:board') || '{}');
        expect(data.lastUrl).toBe('/board/?category=2');
        expect(data.filters).toBeUndefined();

        locationSpy.mockRestore();
    });

    test('uses the container default view when no view preference exists', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        document.body.innerHTML = `
            <div data-view-container data-default-view="grid">
                <button data-view="list"></button>
                <button data-view="grid"></button>
            </div>
        `;

        window.PagePrefs.init();

        expect(document.querySelector('[data-view-container]').classList.contains('tw-view-grid')).toBe(true);
        expect(document.querySelector('[data-view="grid"]').classList.contains('tw-active')).toBe(true);
    });

    test('saves the full URL per active tab without duplicate filter state', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        const locationSpy = jest.spyOn(window, 'location', 'get');
        locationSpy.mockReturnValue({ pathname: '/board/', search: '?tab=internal&category=2' });
        window.PagePrefs.saveCurrentUrl();
        locationSpy.mockReturnValue({ pathname: '/board/', search: '?tab=public&sort=date' });
        window.PagePrefs.saveCurrentUrl();

        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:board') || '{}');
        expect(data.lastUrl).toBe('/board/?tab=public&sort=date');
        expect(data.tabUrls.internal).toBe('/board/?tab=internal&category=2');
        expect(data.tabUrls.public).toBe('/board/?tab=public&sort=date');
        expect(data.filters).toBeUndefined();
        expect(data.filtersByTab).toBeUndefined();

        locationSpy.mockRestore();
    });

    test('saveCurrentUrl writes lastUrl under base scope for multi-page scope', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'bookkeeping');
        document.documentElement.setAttribute('data-prefs-tab', 'transactions');
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/bookkeeping/transaction/',
            search: '?sort=date&order=asc',
            href: 'http://localhost/bookkeeping/transaction/?sort=date&order=asc',
        });

        window.PagePrefs.saveCurrentUrl();

        const parentData = JSON.parse(localStorage.getItem('wikikracja:prefs:bookkeeping') || '{}');
        const subData = JSON.parse(localStorage.getItem('wikikracja:prefs:bookkeeping:transaction') || '{}');
        expect(parentData.lastUrl).toBe('/bookkeeping/transaction/?sort=date&order=asc');
        expect(parentData.tabUrls.transactions).toBe('/bookkeeping/transaction/?sort=date&order=asc');
        expect(subData.lastUrl).toBeUndefined();

        locationSpy.mockRestore();
    });

    test('saveCurrentUrl writes lastUrl for subpage without query', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'glosowania');
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/glosowania/proposition/',
            search: '',
            href: 'http://localhost/glosowania/proposition/',
        });

        window.PagePrefs.saveCurrentUrl();

        const parentData = JSON.parse(localStorage.getItem('wikikracja:prefs:glosowania') || '{}');
        const subData = JSON.parse(localStorage.getItem('wikikracja:prefs:glosowania:proposition') || '{}');
        expect(parentData.lastUrl).toBe('/glosowania/proposition/');
        expect(subData.lastUrl).toBeUndefined();

        locationSpy.mockRestore();
    });

    test('saveCurrentUrl does not store a cross-module HTMX destination', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'glosowania');
        localStorage.setItem('wikikracja:prefs:glosowania', JSON.stringify({ lastUrl: '/glosowania/discussion/' }));
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/bookkeeping/resource/',
            search: '',
            href: 'http://localhost/bookkeeping/resource/',
        });

        window.PagePrefs.saveCurrentUrl();

        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:glosowania') || '{}');
        expect(data.lastUrl).toBe('/glosowania/discussion/');

        locationSpy.mockRestore();
    });

    test('does not overwrite bookkeeping category with a detail view', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'bookkeeping');
        localStorage.setItem('wikikracja:prefs:bookkeeping', JSON.stringify({ lastUrl: '/bookkeeping/partner/' }));
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/bookkeeping/transaction/42/',
            search: '',
            href: 'http://localhost/bookkeeping/transaction/42/',
        });

        window.PagePrefs.saveCurrentUrl();

        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:bookkeeping') || '{}');
        expect(data.lastUrl).toBe('/bookkeeping/partner/');

        locationSpy.mockRestore();
    });

    test('normalizes an old bookkeeping detail URL to its list', () => {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem('wikikracja:prefs:bookkeeping', JSON.stringify({ lastUrl: '/bookkeeping/transaction/42/?q=recent' }));
        document.body.innerHTML = '<a id="finance-link" href="/bookkeeping/transaction/" data-prefs-link-scope="bookkeeping" data-prefs-base-href="/bookkeeping/transaction/">Finance</a>';

        window.PagePrefs.patchSidebarLinks();

        const link = document.getElementById('finance-link');
        expect(link.getAttribute('href')).toBe('/bookkeeping/transaction/?q=recent');
    });

    test('saveCurrentUrl writes lastUrl for obywatele subpage', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'obywatele');
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/obywatele/poczekalnia/',
            search: '',
            href: 'http://localhost/obywatele/poczekalnia/',
        });

        window.PagePrefs.saveCurrentUrl();

        const parentData = JSON.parse(localStorage.getItem('wikikracja:prefs:obywatele') || '{}');
        const subData = JSON.parse(localStorage.getItem('wikikracja:prefs:obywatele:poczekalnia') || '{}');
        expect(parentData.lastUrl).toBe('/obywatele/poczekalnia/');
        expect(subData.lastUrl).toBeUndefined();

        locationSpy.mockRestore();
    });

    test('saveCurrentUrl does not overwrite lastUrl on base scope with empty query', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'tasks');
        localStorage.setItem('wikikracja:prefs:tasks', JSON.stringify({ lastUrl: '/tasks/?tab=mine&category=1' }));
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/tasks/',
            search: '',
            href: 'http://localhost/tasks/',
        });

        window.PagePrefs.saveCurrentUrl();

        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:tasks') || '{}');
        expect(data.lastUrl).toBe('/tasks/?tab=mine&category=1');

        locationSpy.mockRestore();
    });

    test('explicit URL updates can remember clearing filters on a base page', () => {
        if (typeof localStorage === 'undefined') return;
        document.documentElement.setAttribute('data-prefs-scope', 'board');
        localStorage.setItem('wikikracja:prefs:board', JSON.stringify({ lastUrl: '/board/?category=2' }));
        const locationSpy = jest.spyOn(window, 'location', 'get').mockReturnValue({
            pathname: '/board/',
            search: '',
            href: 'http://localhost/board/',
        });

        window.PagePrefs.init(true);

        const data = JSON.parse(localStorage.getItem('wikikracja:prefs:board') || '{}');
        expect(data.lastUrl).toBe('/board/');

        locationSpy.mockRestore();
    });

    test('PagePrefs saves view per tab', () => {
        document.documentElement.setAttribute('data-prefs-scope', 'tasks');
        document.body.innerHTML = `
            <div id="view-container" data-view-container>
                <button data-view="list"></button>
                <button data-view="compact"></button>
            </div>
        `;

        const locationSpy = jest.spyOn(window, 'location', 'get');
        locationSpy.mockReturnValue({ search: '?tab=mine', pathname: '/tasks/', href: 'http://localhost/tasks/?tab=mine' });
        window.PagePrefs.setView('compact');

        let data = window.PagePrefs.read();
        expect(data.views.mine).toBe('compact');
        expect(data.view).toBe('compact');
        expect(document.getElementById('view-container').classList.contains('tw-view-compact')).toBe(true);

        locationSpy.mockReturnValue({ search: '?tab=active', pathname: '/tasks/', href: 'http://localhost/tasks/?tab=active' });
        window.PagePrefs.setView('list');

        data = window.PagePrefs.read();
        expect(data.views.active).toBe('list');
        expect(data.views.mine).toBe('compact');
    });
});

describe('list controls', () => {
    afterEach(() => {
        jest.restoreAllMocks();
        sessionStorage.clear();
    });

    test('toolbar overflow does not auto-collapse the sidebar', () => {
        document.body.innerHTML = `
            <aside id="sidebar"><i id="sidebar-collapse-icon" class="fa-angles-left"></i></aside>
            <div class="tw-toolbar">
                <div data-responsive-controls data-responsive-toolbar-group></div>
            </div>
        `;
        const controls = document.querySelector('[data-responsive-controls]');
        Object.defineProperty(controls, 'clientWidth', { configurable: true, value: 100 });
        Object.defineProperty(controls, 'scrollWidth', { configurable: true, value: 200 });
        controls.getClientRects = () => [{ width: 100 }];
        window.matchMedia = () => ({ matches: true });
        jest.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => callback());

        window.initResponsiveControls(document);

        expect(document.getElementById('sidebar').classList.contains('tw-auto-collapsed')).toBe(false);
    });

    test('exclusive inputs uncheck the other input in their group', () => {
        document.body.innerHTML = `
            <input type="checkbox" data-exclusive-group="visibility" id="public">
            <input type="checkbox" data-exclusive-group="visibility" id="private">
        `;
        window.initExclusiveInputs();

        const publicInput = document.getElementById('public');
        const privateInput = document.getElementById('private');
        publicInput.checked = true;
        publicInput.dispatchEvent(new Event('change', { bubbles: true }));
        privateInput.checked = true;
        privateInput.dispatchEvent(new Event('change', { bubbles: true }));

        expect(privateInput.checked).toBe(true);
        expect(publicInput.checked).toBe(false);
    });

    test('restores the focused search input and caret after a GET reload', () => {
        const markup = `
            <form data-restore-search-focus>
                <input id="transaction-search" name="q" type="search" value="North South">
            </form>
        `;
        document.body.innerHTML = markup;
        window.initSearchFocusRestore(document);

        const form = document.querySelector('form');
        const input = form.querySelector('input');
        input.focus();
        input.setSelectionRange(5, 5);
        form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

        document.body.innerHTML = markup;
        window.initSearchFocusRestore(document);

        const reloadedInput = document.querySelector('input');
        expect(document.activeElement).toBe(reloadedInput);
        expect(reloadedInput.selectionStart).toBe(5);
    });
});
