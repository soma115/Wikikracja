/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'event-form.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

describe('event form frequency fields', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        document.body.innerHTML = `
            <select id="id_frequency">
                <option value="weekly" selected>Weekly</option>
                <option value="monthly_ordinal">Monthly ordinal</option>
            </select>
            <div id="ordinal-fields-row"></div>
        `;
    });

    test('shows ordinal fields only for monthly ordinal frequency', () => {
        const frequency = document.getElementById('id_frequency');
        const row = document.getElementById('ordinal-fields-row');

        window.initEventFormFrequency();
        expect(row.classList.contains('tw-d-none')).toBe(true);

        frequency.value = 'monthly_ordinal';
        frequency.dispatchEvent(new Event('change', {bubbles: true}));
        expect(row.classList.contains('tw-d-none')).toBe(false);

        frequency.value = 'weekly';
        frequency.dispatchEvent(new Event('change', {bubbles: true}));
        expect(row.classList.contains('tw-d-none')).toBe(true);
    });
});
