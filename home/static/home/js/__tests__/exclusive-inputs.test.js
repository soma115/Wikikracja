/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'exclusive-inputs.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

describe('exclusive inputs', () => {
    beforeAll(() => {
        loadModuleScript();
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
});
