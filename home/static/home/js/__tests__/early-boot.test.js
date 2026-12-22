/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'early-boot.js');

function loadScript() {
    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
}

describe('early boot theme restore', () => {
    beforeEach(() => {
        localStorage.clear();
        document.documentElement.removeAttribute('data-theme');
        document.documentElement.removeAttribute('data-theme-preference');
        document.documentElement.removeAttribute('data-citizen-names-hidden');
        document.documentElement.dataset.prefsScope = '';
        window.matchMedia = jest.fn().mockReturnValue({matches: true});
    });

    test('stores and applies an explicit server-side theme preference', () => {
        document.documentElement.dataset.themePreference = 'light';

        loadScript();

        expect(localStorage.getItem('app-theme')).toBe('light');
        expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    });

    test('resolves auto preference through prefers-color-scheme', () => {
        localStorage.setItem('app-theme', 'auto');
        window.matchMedia = jest.fn().mockReturnValue({matches: false});

        loadScript();

        expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    });

    test('restores the citizen-names hidden flag before rendering', () => {
        localStorage.setItem('wikikracja:citizens:hide-names', 'true');

        loadScript();

        expect(document.documentElement.getAttribute('data-citizen-names-hidden')).toBe('true');
    });
});
