/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'django-toasts.js');

function loadScript() {
    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
}

describe('django toasts positioning', () => {
    beforeEach(() => {
        document.body.innerHTML = `
            <main><div class="tw-card"></div></main>
            <div id="django-toasts"></div>
        `;
        window.wkOnReady = (callback) => callback();
    });

    afterEach(() => {
        delete window.wkOnReady;
    });

    test('centers the toast over the first card and reveals it', () => {
        const card = document.querySelector('.tw-card');
        card.getBoundingClientRect = () => ({left: 100, width: 240});

        loadScript();

        const toasts = document.getElementById('django-toasts');
        expect(toasts.style.left).toBe('220px');
        expect(toasts.classList.contains('tw-visible')).toBe(true);
    });

    test('waits for an expanding notification banner before positioning', () => {
        const banner = document.createElement('div');
        banner.className = 'tw-notif-banner-wrap';
        banner.style.setProperty('max-height', '100px');
        document.body.prepend(banner);
        const card = document.querySelector('.tw-card');
        card.getBoundingClientRect = () => ({left: 50, width: 100});

        loadScript();

        const toasts = document.getElementById('django-toasts');
        expect(toasts.classList.contains('tw-visible')).toBe(false);
        banner.dispatchEvent(new Event('transitionend'));
        expect(toasts.style.left).toBe('100px');
        expect(toasts.classList.contains('tw-visible')).toBe(true);
    });
});
