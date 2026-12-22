/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'event-list.js');

function createDom() {
    document.body.innerHTML = `
        <a href="/events/create/">create</a>
        <div id="events-calendar" data-month="2026-02" data-create-event-path="/events/create/">
            <a href="/events/?month=2026-02#day-2026-02-10" class="tw-cal-day-link" data-day="2026-02-10">10</a>
            <a href="/events/?month=2026-02#day-2026-02-11" class="tw-cal-day-link" data-day="2026-02-11">11</a>
            <form><select class="tw-cal-year-select"><option>2026</option></select></form>
        </div>
        <div class="tw-agenda-day" id="day-2026-02-10"></div>
        <div class="tw-agenda-day" id="day-2026-02-11"></div>
        <div data-view-only="grid"><div data-date="2026-02-10"></div><div data-date="2026-02-11"></div></div>
        <div class="tw-events-empty"></div>
    `;
}

describe('events list module', () => {
    let pageCallback;

    beforeAll(() => {
        window.wkOnPageContent = (callback) => { pageCallback = callback; };
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    beforeEach(() => {
        createDom();
        window.history.pushState({}, '', '/events/');
    });

    afterEach(() => {
        document.body.innerHTML = '';
    });

    test('clicking a calendar day filters, highlights and updates create links', () => {
        document.querySelector('[data-day="2026-02-11"]').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(document.querySelector('[data-day="2026-02-11"]').classList.contains('tw-cal-day-link--selected')).toBe(true);
        expect(document.getElementById('day-2026-02-10').classList.contains('tw-d-none')).toBe(true);
        expect(document.getElementById('day-2026-02-11').classList.contains('tw-d-none')).toBe(false);
        expect(document.querySelector('[data-date="2026-02-10"]').classList.contains('tw-d-none')).toBe(true);
        expect(document.querySelector('a[href^="/events/create/"]').searchParams?.get?.('date')).not.toBe('2026-02-11');
        expect(document.querySelector('a[href^="/events/create/"]').getAttribute('href')).toContain('date=2026-02-11');
        expect(window.location.hash).toBe('#day-2026-02-11');
    });

    test('year select auto-submits its form', () => {
        const form = document.querySelector('form');
        form.requestSubmit = jest.fn();
        const select = document.querySelector('.tw-cal-year-select');

        select.dispatchEvent(new Event('change', {bubbles: true}));

        expect(form.requestSubmit).toHaveBeenCalledTimes(1);
    });

    test('page initialization applies a valid same-month day hash', () => {
        window.history.pushState({}, '', '/events/#day-2026-02-10');

        pageCallback();

        expect(document.querySelector('[data-day="2026-02-10"]').classList.contains('tw-cal-day-link--selected')).toBe(true);
        expect(document.getElementById('day-2026-02-11').classList.contains('tw-d-none')).toBe(true);
    });
});
