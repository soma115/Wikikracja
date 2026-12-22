/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_JS_PATH = path.join(__dirname, '..', 'countdowns.js');

function loadModuleScript() {
    new Function(fs.readFileSync(MODULE_JS_PATH, 'utf8'))();
}

describe('countdowns', () => {
    beforeAll(() => {
        loadModuleScript();
    });

    beforeEach(() => {
        jest.useFakeTimers();
        jest.setSystemTime(new Date('2025-01-01T10:00:00Z'));
        window.clearInterval(window.wkCountdownTimer);
        delete window.wkCountdownTimer;
    });

    afterEach(() => {
        window.clearInterval(window.wkCountdownTimer);
        delete window.wkCountdownTimer;
        jest.useRealTimers();
        document.body.innerHTML = '';
    });

    test('formats days, hours and minutes without seconds', () => {
        const end = new Date('2025-01-03T13:04:30Z');
        document.body.innerHTML = `<span data-countdown data-end="${end.toISOString()}"></span>`;

        window.initCountdowns();

        expect(document.querySelector('[data-countdown]').textContent).toBe('2 dni 03:04');
        jest.advanceTimersByTime(60 * 1000);
        expect(document.querySelector('[data-countdown]').textContent).toBe('2 dni 03:03');
    });

    test('clamps elapsed countdowns to zero', () => {
        document.body.innerHTML = '<span data-countdown data-end="2024-12-31T09:00:00.000Z"></span>';

        window.initCountdowns();

        expect(document.querySelector('[data-countdown]').textContent).toBe('00:00');
    });
});
