/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'search-focus-restore.js');

function loadModuleScript() {
    const src = fs.readFileSync(MODULE_JS_PATH, 'utf8');
    new Function(src)();
}

describe('search focus restore', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        document.body.innerHTML = '';
        window.sessionStorage.clear();
    });

    test('restores the focused search input and caret after a GET reload', () => {
        const markup = `
            <form data-restore-search-focus>
                <input id="transaction-search" name="q" type="search" value="North South">
            </form>
        `;
        document.body.innerHTML = markup;
        window.initSearchFocusRestore(document);

        const form = document.querySelector('form');
        const input = form.querySelector('input');
        input.focus();
        input.setSelectionRange(5, 5);
        form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));

        document.body.innerHTML = markup;
        window.initSearchFocusRestore(document);

        const reloadedInput = document.querySelector('input');
        expect(document.activeElement).toBe(reloadedInput);
        expect(reloadedInput.selectionStart).toBe(5);
    });
});
