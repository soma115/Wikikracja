/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'notification-permission-banner.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

function createBanners() {
    document.body.innerHTML = `
        <div class="tw-notif-banner-wrap"><div id="notification-permission-banner">
            <button id="enable-notifications-global" type="button">Enable</button>
            <button id="dismiss-notifications-banner" type="button">Not now</button>
        </div></div>
        <div class="tw-notif-banner-wrap"><div id="notification-blocked-banner">
            <button id="dismiss-blocked-banner" type="button">Dismiss</button>
        </div></div>
    `;
    ['notification-permission-banner', 'notification-blocked-banner'].forEach((id) => {
        Object.defineProperty(document.getElementById(id), 'scrollHeight', {configurable: true, value: 42});
    });
}

describe('notification permission banner', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        localStorage.clear();
        createBanners();
        window.Notification = {
            permission: 'default',
            requestPermission: jest.fn(() => Promise.resolve('default')),
        };
    });

    afterEach(() => {
        delete window.Notification;
        document.body.innerHTML = '';
    });

    test('shows the permission banner when the browser permission is default', () => {
        window.initNotificationPermissionBanner();

        const banner = document.getElementById('notification-permission-banner');
        expect(banner.parentElement.style.getPropertyValue('--banner-max-height')).toBe('42px');
    });

    test('dismissing the banner hides it and stores an expiry timestamp', () => {
        window.initNotificationPermissionBanner();
        const banner = document.getElementById('notification-permission-banner');

        document.getElementById('dismiss-notifications-banner').click();

        expect(banner.parentElement.style.getPropertyValue('--banner-max-height')).toBe('0');
        expect(Number(localStorage.getItem('notification-banner-dismissed'))).toBeGreaterThan(Date.now());
    });

    test('shows the blocked banner when browser permission is denied', () => {
        window.Notification.permission = 'denied';

        window.initNotificationPermissionBanner();

        const blocked = document.getElementById('notification-blocked-banner');
        expect(blocked.parentElement.style.getPropertyValue('--banner-max-height')).toBe('42px');
    });
});
