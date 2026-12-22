/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'activity-page.js');

describe('activity page module', () => {
    beforeEach(() => {
        document.body.innerHTML = `
            <div class="tw-section" data-mark-all-read-url="/activity/mark-all-read/">
                <button id="tw-btn-mark-all" type="button">mark</button>
            </div>
        `;
        window.history.pushState({}, '', '/activity/?unread=1');
        window.WK_SEARCH_KEYS = {ACTIVITY_TYPES: 'activity-types'};
        window.initChipFilters = jest.fn();
        window.wkOnPageContent = (callback) => callback();
        window.apiFetch = jest.fn(() => Promise.resolve({json: () => Promise.resolve({success: false})}));
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    afterEach(() => {
        document.body.innerHTML = '';
        window.history.pushState({}, '', '/');
        delete window.WK_SEARCH_KEYS;
        delete window.initChipFilters;
        delete window.wkOnPageContent;
        delete window.apiFetch;
    });

    test('initializes activity chip filters', () => {
        expect(window.initChipFilters).toHaveBeenCalledWith({
            formId: 'activity-filter-form',
            storageKey: 'activity-types',
        });
    });

    test('posts mark-all-read with the current query string', () => {
        document.getElementById('tw-btn-mark-all').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(window.apiFetch).toHaveBeenCalledWith('/activity/mark-all-read/?unread=1', {method: 'POST'});
    });
});
