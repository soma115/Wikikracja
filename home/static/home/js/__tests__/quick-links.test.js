/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'quick-links.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(src)();
}

function createLinks() {
    document.body.innerHTML = `
        <div id="onboarding-card">
            <div class="tw-progress-bar" data-progress="0"></div>
            <span class="tw-progress-label"></span>
            <div class="tw-quick-link-row">
                <a href="/one/">one</a>
                <i class="tw-quick-link-circle far fa-circle" data-link-id="1"></i>
            </div>
            <div class="tw-quick-link-row">
                <a href="/two/">two</a>
                <i class="tw-quick-link-circle far fa-circle" data-link-id="2"></i>
            </div>
        </div>
    `;
}

describe('quick links read state', () => {
    beforeAll(() => {
        window.wkOnReady = (callback) => callback();
        loadScript();
    });

    beforeEach(() => {
        localStorage.clear();
        createLinks();
        window.initQuickLinks();
    });

    afterEach(() => {
        document.body.innerHTML = '';
    });

    test('clicking the circle toggles read state and progress', () => {
        const circle = document.querySelector('[data-link-id="1"]');
        circle.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(JSON.parse(localStorage.getItem('quick_links_read'))).toEqual([1]);
        expect(circle.classList.contains('tw-is-read')).toBe(true);
        expect(document.querySelector('.tw-progress-label').textContent).toBe('1/2');
        expect(document.querySelector('.tw-progress-bar').dataset.progress).toBe('50');
    });

    test('left-clicking a link marks it read once', () => {
        const link = document.querySelector('.tw-quick-link-row a');
        link.dispatchEvent(new MouseEvent('mousedown', {bubbles: true, button: 0}));
        link.dispatchEvent(new MouseEvent('mousedown', {bubbles: true, button: 0}));

        expect(JSON.parse(localStorage.getItem('quick_links_read'))).toEqual([1]);
    });
});
