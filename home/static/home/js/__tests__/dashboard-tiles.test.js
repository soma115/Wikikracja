/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'dashboard-tiles.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    const run = new Function(src);
    run();
}

function createDom() {
    document.body.innerHTML = `
        <div id="dashboard-grid">
            <div class="tw-dashboard-tile" data-tile-id="activity">
                <div class="tw-tile-heading">Activity</div>
            </div>
            <div class="tw-dashboard-tile tw-d-none" data-tile-id="calendar">
                <div class="tw-tile-heading">Calendar</div>
            </div>
            <div class="tw-dashboard-tile" data-tile-id="chat">
                <div class="tw-tile-heading">Chat</div>
            </div>
        </div>
        <div id="dashboard-tiles-bar"
             data-save-url="/dashboard-tiles/"
             data-label-show="Show tile"
             data-label-hide="Hide tile">
            <button type="button" id="dashboard-tiles-toggle" aria-expanded="false" aria-controls="dashboard-tiles-panel">
                <span id="dashboard-tiles-hidden-count" class="tw-badge-status tw-d-none"></span>
            </button>
            <div id="dashboard-tiles-panel" class="tw-d-none" role="group"></div>
        </div>
    `;
}

function okFetch() {
    return jest.fn(() => Promise.resolve({
        ok: true,
        json: () => Promise.resolve({success: true, hidden: []}),
    }));
}

describe('dashboard tiles visibility', () => {
    beforeEach(() => {
        window.wkOnReady = (cb) => cb();
        window.apiFetch = okFetch();
        window.showToast = jest.fn();
        createDom();
        loadScript();
    });

    afterEach(() => {
        delete window.wkOnReady;
        delete window.apiFetch;
        delete window.showToast;
        document.body.innerHTML = '';
    });

    test('builds a panel row per tile and counts hidden tiles', () => {
        const rows = document.querySelectorAll('.tw-dashboard-tile-item');
        expect(rows).toHaveLength(3);
        expect(rows[0].querySelector('.tw-dashboard-tile-item-name').textContent).toBe('Activity');
        expect(rows[1].classList.contains('tw-dashboard-tile-item--hidden')).toBe(true);
        const badge = document.getElementById('dashboard-tiles-hidden-count');
        expect(badge.textContent).toBe('1');
        expect(badge.classList.contains('tw-d-none')).toBe(false);
    });

    test('hiding a tile updates DOM and posts the hidden id list', async () => {
        const row = document.querySelectorAll('.tw-dashboard-tile-item')[0];
        row.click();

        const activity = document.querySelector('[data-tile-id="activity"]');
        expect(activity.classList.contains('tw-d-none')).toBe(true);
        expect(window.apiFetch).toHaveBeenCalledWith('/dashboard-tiles/', {
            method: 'POST',
            body: {hidden: ['activity', 'calendar']},
        });
        await Promise.resolve();
    });

    test('showing a hidden tile removes it from the posted list', async () => {
        const row = document.querySelectorAll('.tw-dashboard-tile-item')[1];
        row.click();

        const calendar = document.querySelector('[data-tile-id="calendar"]');
        expect(calendar.classList.contains('tw-d-none')).toBe(false);
        expect(window.apiFetch).toHaveBeenCalledWith('/dashboard-tiles/', {
            method: 'POST',
            body: {hidden: []},
        });
        await Promise.resolve();
    });

    test('rolls back the tile state when saving fails', async () => {
        window.apiFetch = jest.fn(() => Promise.resolve({
            ok: false,
            json: () => Promise.resolve({success: false}),
        }));
        document.body.innerHTML = '';
        createDom();
        loadScript();

        const row = document.querySelectorAll('.tw-dashboard-tile-item')[0];
        row.click();
        for (let index = 0; index < 8; index++) await Promise.resolve();

        const activity = document.querySelector('[data-tile-id="activity"]');
        expect(activity.classList.contains('tw-d-none')).toBe(false);
        expect(window.showToast).toHaveBeenCalled();
    });

    test('caps panel height to the viewport space below the toggle', () => {
        const toggleBtn = document.getElementById('dashboard-tiles-toggle');
        toggleBtn.getBoundingClientRect = () => ({top: 50, bottom: 82});
        toggleBtn.click();

        const panel = document.getElementById('dashboard-tiles-panel');
        expect(panel.style.maxHeight).toBe(`${window.innerHeight - 82 - 16}px`);
    });

    test('enforces a minimum panel height on tiny viewports', () => {
        const original = window.innerHeight;
        Object.defineProperty(window, 'innerHeight', {writable: true, configurable: true, value: 100});
        const toggleBtn = document.getElementById('dashboard-tiles-toggle');
        toggleBtn.getBoundingClientRect = () => ({top: 50, bottom: 82});
        toggleBtn.click();

        const panel = document.getElementById('dashboard-tiles-panel');
        expect(panel.style.maxHeight).toBe('140px');
        Object.defineProperty(window, 'innerHeight', {writable: true, configurable: true, value: original});
    });

    test('toggle button opens and closes the panel; outside click closes it', () => {
        const toggleBtn = document.getElementById('dashboard-tiles-toggle');
        const panel = document.getElementById('dashboard-tiles-panel');

        toggleBtn.click();
        expect(panel.classList.contains('tw-d-none')).toBe(false);
        expect(toggleBtn.getAttribute('aria-expanded')).toBe('true');

        document.body.click();
        expect(panel.classList.contains('tw-d-none')).toBe(true);

        toggleBtn.click();
        expect(panel.classList.contains('tw-d-none')).toBe(false);
        document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'}));
        expect(panel.classList.contains('tw-d-none')).toBe(true);
    });
});
