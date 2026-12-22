/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'person-push-toggle.js');

describe('person push toggle', () => {
    beforeAll(() => {
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    beforeEach(() => {
        document.body.innerHTML = '<input type="checkbox" id="toggle-person-push" data-url="/push/toggle/" checked>';
        window.apiFetch = jest.fn(() => Promise.resolve({json: () => Promise.resolve({success: true})}));
    });

    afterEach(() => {
        document.body.innerHTML = '';
        delete window.apiFetch;
    });

    test('posts the new enabled state', () => {
        const toggle = document.getElementById('toggle-person-push');
        toggle.checked = false;
        toggle.dispatchEvent(new Event('change', {bubbles: true}));

        expect(window.apiFetch).toHaveBeenCalledWith('/push/toggle/', {method: 'POST', body: {enabled: false}});
    });

    test('restores the previous state when saving fails', async () => {
        window.apiFetch = jest.fn(() => Promise.resolve({json: () => Promise.resolve({success: false})}));
        const toggle = document.getElementById('toggle-person-push');
        toggle.checked = false;
        toggle.dispatchEvent(new Event('change', {bubbles: true}));

        for (let index = 0; index < 6; index++) await Promise.resolve();
        expect(toggle.checked).toBe(true);
    });
});
