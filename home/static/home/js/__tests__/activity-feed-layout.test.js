/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'activity-feed-layout.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(src)();
}

function setHeight(element, property, value) {
    Object.defineProperty(element, property, {
        configurable: true,
        get() { return value; },
    });
}

function createFeed(rowHeights) {
    document.body.innerHTML = `
        <div class="tw-card">
            <div class="tw-card-header">Activity</div>
            <div id="activity-feed-body">
                ${rowHeights.map(() => '<div class="tw-activity-feed-row">row</div>').join('')}
            </div>
            <a id="activity-feed-more" class="tw-d-none" href="/activity/">more</a>
        </div>
    `;
    const card = document.querySelector('.tw-card');
    const header = card.querySelector('.tw-card-header');
    setHeight(card, 'clientHeight', 100);
    setHeight(header, 'offsetHeight', 20);
    card.querySelectorAll('.tw-activity-feed-row').forEach((row, index) => {
        setHeight(row, 'offsetHeight', rowHeights[index]);
    });
    return {
        rows: Array.from(card.querySelectorAll('.tw-activity-feed-row')),
        more: document.getElementById('activity-feed-more'),
    };
}

describe('activity feed layout', () => {
    beforeEach(() => {
        window.wkOnReady = (callback) => callback();
        loadScript();
    });

    afterEach(() => {
        document.body.innerHTML = '';
    });

    test('hides rows that do not fit and reveals the more link', () => {
        const {rows, more} = createFeed([30, 30, 30]);
        window.initActivityFeedLayout();

        expect(rows.map((row) => row.classList.contains('tw-d-none'))).toEqual([false, false, true]);
        expect(more.classList.contains('tw-d-none')).toBe(false);
    });

    test('restores rows before measuring so a larger card can reveal them again', () => {
        const {rows, more} = createFeed([30, 30, 30]);
        rows[1].classList.add('tw-d-none');
        window.initActivityFeedLayout();

        expect(rows[1].classList.contains('tw-d-none')).toBe(false);
        expect(more.classList.contains('tw-d-none')).toBe(false);
    });
});
