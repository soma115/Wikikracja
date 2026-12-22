/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'task-form.js');

test('task form initializes popovers idempotently', () => {
    document.body.innerHTML = '<button data-tw-toggle="popover">help</button>';
    const instances = new Map();
    window.TwPopover = {getOrCreateInstance: jest.fn((element) => {
        if (!instances.has(element)) instances.set(element, {element});
        return instances.get(element);
    })};
    let callback;
    window.wkOnPageContent = (cb) => { callback = cb; cb(); };

    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    callback();

    const element = document.querySelector('[data-tw-toggle="popover"]');
    expect(window.TwPopover.getOrCreateInstance).toHaveBeenCalledTimes(2);
    expect(window.TwPopover.getOrCreateInstance).toHaveBeenNthCalledWith(1, element);
    expect(instances.size).toBe(1);

    document.body.innerHTML = '';
    delete window.TwPopover;
    delete window.wkOnPageContent;
});
