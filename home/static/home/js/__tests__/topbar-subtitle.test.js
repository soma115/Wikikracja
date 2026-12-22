/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'topbar-subtitle.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

function createTopbar() {
    document.body.innerHTML = `
        <div id="topbar-subtitle" class="tw-d-none">
            <a id="topbar-subtitle-link"><span id="topbar-subtitle-text"></span></a>
        </div>
    `;
}

describe('topbar subtitle', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        document.body.innerHTML = '';
    });

    test('prefers the active stepper step and exposes its link', () => {
        createTopbar();
        document.body.insertAdjacentHTML('beforeend', `
            <nav class="tw-stepper-nav"><div class="tw-stepper-step-wrap tw-active">
                <a class="tw-stepper-step" href="/tasks/?tab=mine"><span class="tw-stepper-step-label">My tasks</span></a>
            </div></nav>
        `);

        window.updateTopbarSubtitle();

        expect(document.getElementById('topbar-subtitle-text').textContent).toBe('My tasks');
        expect(document.getElementById('topbar-subtitle-link').getAttribute('href')).toBe('http://localhost/tasks/?tab=mine');
        expect(document.getElementById('topbar-subtitle').classList.contains('tw-d-none')).toBe(false);
    });

    test('uses the active sort label when no stepper step is active', () => {
        createTopbar();
        document.body.insertAdjacentHTML('beforeend', `
            <div class="tw-toolbar"><a class="tw-sort-btn tw-active" href="/board/?sort=date"><span class="tw-sort-btn-label">Newest</span></a></div>
        `);

        window.updateTopbarSubtitle();

        expect(document.getElementById('topbar-subtitle-text').textContent).toBe('Newest');
        expect(document.getElementById('topbar-subtitle-link').getAttribute('href')).toBe('http://localhost/board/?sort=date');
    });

    test('hides the subtitle when there is no linked active context', () => {
        createTopbar();

        window.updateTopbarSubtitle();

        expect(document.getElementById('topbar-subtitle').classList.contains('tw-d-none')).toBe(true);
    });
});
