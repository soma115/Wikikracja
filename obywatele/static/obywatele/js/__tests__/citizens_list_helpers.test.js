/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'citizens_list_helpers.js');

describe('citizens list search helpers', () => {
    beforeEach(() => {
        delete window.wkCitizensListHelpers;
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    afterEach(() => {
        delete window.wkCitizensListHelpers;
    });

    test('normalizes surrounding whitespace and letter case', () => {
        expect(window.wkCitizensListHelpers.normalizeSearchQuery('  ŁÓDŹ  ')).toBe('łódź');
    });

    test('matches case-insensitively and treats an empty query as a match', () => {
        const {matchesSearchText} = window.wkCitizensListHelpers;

        expect(matchesSearchText('Alice Example', 'alice')).toBe(true);
        expect(matchesSearchText('Bob Example', 'alice')).toBe(false);
        expect(matchesSearchText(null, '')).toBe(true);
    });
});
