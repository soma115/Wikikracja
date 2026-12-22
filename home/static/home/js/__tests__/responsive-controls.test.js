/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'responsive-controls.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

describe('responsive controls', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    afterEach(() => {
        jest.restoreAllMocks();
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
});
