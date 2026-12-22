/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'dashboard-page.js');

function loadScript() {
    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
}

function createDashboard() {
    document.body.innerHTML = `
        <div id="dashboard-grid" data-layout-storage-key="dashboardLayout-42">
            <div class="tw-dashboard-tile" data-tile-id="one"></div>
        </div>
        <a id="dash-my-tasks" href="/tasks/?tab=mine">tasks</a>
        <div id="calendar" data-calendar-url="/events/calendar/">
            <button class="tw-cal-nav" data-month="2026-02">next</button>
        </div>
        <div id="featured-docs-carousel">
            <div class="tw-featured-carousel-track">
                <div class="tw-featured-carousel-item">one</div>
                <div class="tw-featured-carousel-item">two</div>
            </div>
            <button data-carousel-prev>prev</button>
            <button data-carousel-next>next</button>
        </div>
    `;
}

describe('dashboard page module', () => {
    let pageCallback;

    beforeEach(() => {
        jest.useFakeTimers();
        createDashboard();
        window.initSortableGrid = jest.fn();
        window.PagePrefs = {read: jest.fn(() => ({lastUrl: '/tasks/?category=3&sort=title&tab=all'}))};
        window.wkOnPageContent = jest.fn((callback) => {
            pageCallback = callback;
            callback();
        });
        window.fetch = jest.fn(() => Promise.resolve({text: () => Promise.resolve('<button class="tw-cal-nav" data-month="2026-03">next</button>')}));
        loadScript();
    });

    afterEach(() => {
        jest.useRealTimers();
        document.body.innerHTML = '';
        delete window.initSortableGrid;
        delete window.PagePrefs;
        delete window.wkOnPageContent;
        delete window.fetch;
    });

    test('initializes the sortable grid once with the server-provided storage key', () => {
        pageCallback();

        expect(window.initSortableGrid).toHaveBeenCalledTimes(1);
        expect(window.initSortableGrid).toHaveBeenCalledWith(document.getElementById('dashboard-grid'), {storageKey: 'dashboardLayout-42'});
    });

    test('adds saved non-tab task filters to the dashboard link', () => {
        const link = document.getElementById('dash-my-tasks');

        expect(link.getAttribute('href')).toBe('/tasks/?tab=mine&category=3&sort=title');
    });

    test('advances the featured carousel and stops its timer when the tile is gone', () => {
        const track = document.querySelector('.tw-featured-carousel-track');
        jest.advanceTimersByTime(6000);
        expect(track.style.transform).toBe('translateX(-100%)');

        document.getElementById('featured-docs-carousel').remove();
        pageCallback();
        track.style.transform = '';
        jest.advanceTimersByTime(12000);
        expect(track.style.transform).toBe('');
    });

    test('loads calendar months through a delegated navigation handler', async () => {
        document.querySelector('.tw-cal-nav').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(window.fetch).toHaveBeenCalledWith('/events/calendar/?month=2026-02', {headers: {'X-Requested-With': 'XMLHttpRequest'}});
        for (let index = 0; index < 6; index++) await Promise.resolve();
        expect(document.getElementById('calendar').innerHTML).toContain('2026-03');
    });
});
