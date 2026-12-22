/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'chip-filters.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

function createFilterForm() {
    document.body.innerHTML = `
        <form id="filter-form">
            <label id="sp-select-all" class="tw-chip"><input type="checkbox" value="all" class="tw-chip-input"></label>
            <label class="tw-chip"><input type="checkbox" name="types" value="tasks" class="tw-chip-input"></label>
            <label class="tw-chip"><input type="checkbox" name="types" value="events" class="tw-chip-input"></label>
            <input id="filter-query" type="search">
        </form>
    `;
    const form = document.getElementById('filter-form');
    form.requestSubmit = jest.fn();
    return form;
}

describe('chip filters', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        jest.useFakeTimers();
        localStorage.clear();
        document.body.innerHTML = '';
    });

    afterEach(() => {
        jest.useRealTimers();
        delete window.WK_SEARCH_KEYS;
    });

    test('select-all toggles every chip, saves values and submits after the debounce', () => {
        const form = createFilterForm();
        window.initChipFilters({formId: 'filter-form', storageKey: 'filter-values'});
        const allInput = document.querySelector('#sp-select-all input');

        allInput.checked = true;
        allInput.dispatchEvent(new Event('change', {bubbles: true}));

        expect(Array.from(document.querySelectorAll('input[name="types"]')).map((input) => input.checked)).toEqual([true, true]);
        expect(JSON.parse(localStorage.getItem('filter-values'))).toEqual(['tasks', 'events']);
        jest.advanceTimersByTime(80);
        expect(form.requestSubmit).toHaveBeenCalledTimes(1);
    });

    test('restores stored chips and query then submits the restored filter state', () => {
        const form = createFilterForm();
        localStorage.setItem('filter-values', JSON.stringify(['tasks']));
        localStorage.setItem('search-query', 'north');
        window.WK_SEARCH_KEYS = {QUERY: 'search-query'};

        window.initChipFilters({formId: 'filter-form', storageKey: 'filter-values', queryInputId: 'filter-query'});

        expect(document.querySelector('input[value="tasks"]').checked).toBe(true);
        expect(document.querySelector('input[value="events"]').checked).toBe(false);
        expect(document.getElementById('filter-query').value).toBe('north');
        jest.advanceTimersByTime(80);
        expect(form.requestSubmit).toHaveBeenCalledTimes(1);
    });
});
