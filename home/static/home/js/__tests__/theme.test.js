/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'theme.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(src)();
}

describe('theme module', () => {
    let mediaListeners;
    let media;

    beforeEach(() => {
        document.documentElement.setAttribute('data-theme', 'light');
        document.body.innerHTML = '<button id="theme-toggle-btn" data-url="/theme/"></button>';
        localStorage.clear();
        mediaListeners = {};
        media = {
            matches: false,
            addEventListener(type, callback) { mediaListeners[type] = callback; },
        };
        window.matchMedia = jest.fn(() => media);
        window.wkOnReady = (callback) => callback();
        window.apiFetch = jest.fn(() => Promise.resolve({ok: true}));
        loadScript();
    });

    afterEach(() => {
        document.documentElement.removeAttribute('data-theme');
        delete window.apiFetch;
    });

    test('toggle stores the next theme and posts the preference', () => {
        document.getElementById('theme-toggle-btn').click();

        expect(document.documentElement.getAttribute('data-theme')).toBe('tokyo-night');
        expect(localStorage.getItem('app-theme')).toBe('dark');
        expect(window.apiFetch).toHaveBeenCalledWith('/theme/', {
            method: 'POST',
            body: {value: 'dark'},
        });
    });

    test('auto theme follows system changes only while auto is selected', () => {
        localStorage.setItem('app-theme', 'auto');
        media.matches = true;
        mediaListeners.change();

        expect(document.documentElement.getAttribute('data-theme')).toBe('tokyo-night');

        document.documentElement.setAttribute('data-theme', 'light');
        localStorage.setItem('app-theme', 'light');
        media.matches = false;
        mediaListeners.change();

        expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    });
});
