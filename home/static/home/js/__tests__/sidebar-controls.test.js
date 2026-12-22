/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'sidebar-controls.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

function createSidebar() {
    document.body.innerHTML = `
        <aside id="sidebar">
            <button id="sidebar-close-btn" type="button"></button>
            <button id="sidebar-collapse-btn" type="button"><i id="sidebar-collapse-icon" class="fa-angles-left"></i></button>
        </aside>
        <div id="sidebar-overlay" class="tw-d-none"></div>
        <button id="sidebar-toggle" type="button"></button>
        <main class="tw-main-area"></main>
    `;
}

describe('sidebar controls', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        localStorage.clear();
        createSidebar();
    });

    test('opens and closes the mobile sidebar through its controls', () => {
        window.initSidebarControls();
        const sidebar = document.getElementById('sidebar');
        const overlay = document.getElementById('sidebar-overlay');

        document.getElementById('sidebar-toggle').click();
        expect(sidebar.classList.contains('tw-sidebar-open')).toBe(true);
        expect(overlay.classList.contains('tw-d-none')).toBe(false);

        document.getElementById('sidebar-close-btn').click();
        expect(sidebar.classList.contains('tw-sidebar-open')).toBe(false);
        expect(overlay.classList.contains('tw-d-none')).toBe(true);

        document.getElementById('sidebar-toggle').click();
        overlay.click();
        expect(sidebar.classList.contains('tw-sidebar-open')).toBe(false);
    });

    test('restores and persists the collapsed desktop state', () => {
        localStorage.setItem('sidebar_collapsed', 'true');
        window.initSidebarControls();
        const sidebar = document.getElementById('sidebar');
        const mainArea = document.querySelector('.tw-main-area');

        expect(sidebar.classList.contains('tw-collapsed')).toBe(true);
        expect(mainArea.classList.contains('tw-sidebar-collapsed')).toBe(true);
        expect(document.getElementById('sidebar-collapse-icon').classList.contains('fa-angles-right')).toBe(true);

        document.getElementById('sidebar-collapse-btn').click();

        expect(sidebar.classList.contains('tw-collapsed')).toBe(false);
        expect(mainArea.classList.contains('tw-sidebar-collapsed')).toBe(false);
        expect(localStorage.getItem('sidebar_collapsed')).toBe('false');
    });
});
