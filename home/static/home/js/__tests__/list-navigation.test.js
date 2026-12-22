/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'list-navigation.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

describe('list navigation helpers', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        window.wkNavigate = jest.fn();
        window.history.pushState({}, '', '/');
    });

    afterEach(() => {
        window.history.pushState({}, '', '/');
        delete window.wkNavigate;
        document.body.innerHTML = '';
    });

    test('category chips toggle the category query parameter', () => {
        document.body.innerHTML = '<a href="#" class="tw-category-chip" data-category="documents">Documents</a>';

        document.querySelector('.tw-category-chip').click();
        expect(window.wkNavigate).toHaveBeenCalledWith('http://localhost/?category=documents');

        window.wkNavigate.mockClear();
        window.history.pushState({}, '', '/?category=documents');
        document.querySelector('.tw-category-chip').click();
        expect(window.wkNavigate).toHaveBeenCalledWith('http://localhost/');
    });

    test('report year selection navigates to the selected report year', () => {
        document.body.innerHTML = '<select id="yearSelect" data-report-list-url="/reports/"><option value="2024" selected>2024</option></select>';

        document.getElementById('yearSelect').dispatchEvent(new Event('change', {bubbles: true}));

        expect(window.wkNavigate).toHaveBeenCalledWith('/reports/?year=2024');
    });
});
