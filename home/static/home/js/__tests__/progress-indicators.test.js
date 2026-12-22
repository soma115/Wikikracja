/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'progress-indicators.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

describe('progress indicators', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    test('applies the CSS variable and ARIA value from data-progress', () => {
        document.body.innerHTML = '<div role="progressbar" data-progress="66.7"></div><div data-progress="20"></div>';

        window.initProgressIndicators(document);

        const progressbar = document.querySelector('[role="progressbar"]');
        expect(progressbar.style.getPropertyValue('--progress')).toBe('66.7%');
        expect(progressbar.getAttribute('aria-valuenow')).toBe('66.7');
        expect(document.querySelectorAll('[data-progress]')[1].style.getPropertyValue('--progress')).toBe('20%');
    });
});
