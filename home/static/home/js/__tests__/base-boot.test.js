/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'base-boot.js');

function loadScript() {
    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
}

describe('base boot configuration', () => {
    beforeEach(() => {
        document.documentElement.dataset.linkTitlesUrl = '/link-titles/';
        document.documentElement.dataset.toggleBookmarkUrl = '/toggle-bookmark/';
        document.documentElement.dataset.presenceGreenMinutes = '5';
        document.documentElement.dataset.presenceYellowDays = '30';
        document.body.innerHTML = `
            <script id="presence-config" type="application/json">
                {"greenMinutes": 7, "yellowDays": 21, "i18n": {"now": "Active now"}}
            </script>
        `;
        window.htmx = {config: {}};
    });

    afterEach(() => {
        document.body.innerHTML = '';
        delete window.htmx;
    });

    test('configures htmx and exposes action URLs', () => {
        loadScript();

        expect(window.htmx.config.disableSelector).toBe('form:not([method="get"]), [hx-disable], [data-hx-disable]');
        expect(window.htmx.config.historyRestoreAsHxRequest).toBe(false);
        expect(window.LINK_TITLES_URL).toBe('/link-titles/');
        expect(window.TOGGLE_BOOKMARK_URL).toBe('/toggle-bookmark/');
    });

    test('reads presence labels and thresholds from JSON configuration', () => {
        loadScript();

        expect(window.WK_PRESENCE_GREEN_MINUTES).toBe(7);
        expect(window.WK_PRESENCE_YELLOW_DAYS).toBe(21);
        expect(window.WK_PRESENCE_I18N).toEqual({now: 'Active now'});
    });

    test('falls back to root data attributes when JSON configuration is absent', () => {
        document.body.innerHTML = '';

        loadScript();

        expect(window.WK_PRESENCE_GREEN_MINUTES).toBe(5);
        expect(window.WK_PRESENCE_YELLOW_DAYS).toBe(30);
        expect(window.WK_PRESENCE_I18N).toEqual({});
    });
});
