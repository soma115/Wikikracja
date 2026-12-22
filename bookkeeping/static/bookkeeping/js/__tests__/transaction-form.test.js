/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'transaction-form.js');

describe('transaction form amount precision', () => {
    beforeEach(() => {
        document.body.innerHTML = `
            <script type="application/json" id="asset-decimal-places">{"1": 0, "2": 3}</script>
            <select id="id_entity"><option value="1">A</option><option value="2">B</option></select>
            <input id="id_amount" step="0.01">
        `;
        window.readJsonScript = (id, fallback) => {
            const element = document.getElementById(id);
            return element ? JSON.parse(element.textContent) : fallback;
        };
        window.wkOnPageContent = (callback) => callback();
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    afterEach(() => {
        document.body.innerHTML = '';
        delete window.readJsonScript;
        delete window.wkOnPageContent;
    });

    test('sets the initial step from the selected entity', () => {
        expect(document.getElementById('id_amount').getAttribute('step')).toBe('1');
    });

    test('updates the step when the entity changes', () => {
        const select = document.getElementById('id_entity');
        select.value = '2';
        select.dispatchEvent(new Event('change', {bubbles: true}));

        expect(document.getElementById('id_amount').getAttribute('step')).toBe('0.001');
    });
});
