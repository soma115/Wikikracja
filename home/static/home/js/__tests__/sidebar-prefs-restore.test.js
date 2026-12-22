/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'sidebar-prefs-restore.js');

function loadScript() {
    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
}

describe('sidebar preferences restore boot script', () => {
    afterEach(() => {
        delete window.PagePrefs;
    });

    test('invokes the shared sidebar link patcher when available', () => {
        window.PagePrefs = {patchSidebarLinks: jest.fn()};

        loadScript();

        expect(window.PagePrefs.patchSidebarLinks).toHaveBeenCalledTimes(1);
    });

    test('does nothing before PagePrefs is available', () => {
        expect(() => loadScript()).not.toThrow();
    });
});
