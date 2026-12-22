/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'search-page.js');

test('search page initializes its chip filters with the preserved options', () => {
    window.WK_SEARCH_KEYS = {CATS: 'search-cats'};
    window.initChipFilters = jest.fn();
    window.wkOnPageContent = (callback) => callback();

    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();

    expect(window.initChipFilters).toHaveBeenCalledWith({
        formId: 'search-form',
        storageKey: 'search-cats',
        queryInputId: 'sq',
        submitOnlyWithQuery: true,
    });

    delete window.WK_SEARCH_KEYS;
    delete window.initChipFilters;
    delete window.wkOnPageContent;
});
