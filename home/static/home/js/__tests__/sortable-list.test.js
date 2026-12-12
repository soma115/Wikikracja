/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'sortable-list.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    const run = new Function(src);
    run();
}

function createDom() {
    document.body.innerHTML = `
        <div id="dashboard-grid">
            <a href="/obywatele/" class="tw-dashboard-tile" data-tile-id="active-users">
                <div class="tw-dashboard-tile-header">Active users</div>
            </a>
            <div class="tw-dashboard-tile" data-tile-id="chat">
                <div class="tw-dashboard-tile-header">Chat</div>
            </div>
        </div>
    `;
}

describe('initSortableGrid', () => {
    let sortableOptions;

    beforeEach(() => {
        jest.useFakeTimers();
        sortableOptions = null;
        window.Sortable = {
            create: jest.fn((el, opts) => {
                sortableOptions = opts;
                return {destroy: jest.fn()};
            }),
        };
        createDom();
        loadScript();
        window.initSortableGrid(document.getElementById('dashboard-grid'), {storageKey: 'test-layout'});
    });

    afterEach(() => {
        jest.useRealTimers();
        delete window.Sortable;
        document.body.innerHTML = '';
    });

    function clickTile() {
        const tile = document.querySelector('[data-tile-id="active-users"]');
        const event = new MouseEvent('click', {bubbles: true, cancelable: true});
        tile.dispatchEvent(event);
        return event;
    }

    test('suppresses the click fired right after a drag ends', () => {
        sortableOptions.onEnd();

        const event = clickTile();
        expect(event.defaultPrevented).toBe(true);
    });

    test('does not suppress clicks without a preceding drag', () => {
        const event = clickTile();
        expect(event.defaultPrevented).toBe(false);
    });

    test('stops suppressing after the suppression window passes', () => {
        sortableOptions.onEnd();
        jest.advanceTimersByTime(200);

        const event = clickTile();
        expect(event.defaultPrevented).toBe(false);
    });

    test('saves the tile order to localStorage on drag end', () => {
        sortableOptions.onEnd();

        expect(JSON.parse(localStorage.getItem('test-layout'))).toEqual(['active-users', 'chat']);
    });
});
