/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'topbar-search.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(src)();
}

function createForm(value = '') {
    document.body.innerHTML = `
        <form id="topbar-search-form">
            <input id="topbar-q" type="search" value="${value}">
        </form>
    `;
}

describe('topbar search persistence', () => {
    beforeEach(() => {
        localStorage.clear();
        window.WK_SEARCH_KEYS = {QUERY: 'search-query'};
        window.wkOnReady = (callback) => callback();
    });

    afterEach(() => {
        document.body.innerHTML = '';
        delete window.WK_SEARCH_KEYS;
    });

    test('restores a stored query into an empty input', () => {
        localStorage.setItem('search-query', 'budget');
        createForm();
        loadScript();

        expect(document.getElementById('topbar-q').value).toBe('budget');
    });

    test('stores a non-empty query on submit and removes an empty one', () => {
        createForm('roads');
        loadScript();
        const input = document.getElementById('topbar-q');
        const form = document.getElementById('topbar-search-form');

        form.dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}));
        expect(localStorage.getItem('search-query')).toBe('roads');

        input.value = '';
        form.dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}));
        expect(localStorage.getItem('search-query')).toBeNull();
    });
});
