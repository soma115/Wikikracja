/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'site-admin-quick-links.js');

function createDom() {
    document.body.innerHTML = `
        <form id="tw-quick-link-form" data-add-title="Add new link" data-edit-title="Edit link" data-add-label="Add" data-save-label="Save">
            <input type="hidden" name="csrfmiddlewaretoken" value="csrf">
            <input type="hidden" name="save_quick_link" value="1" id="form-action">
            <span id="form-title">Add new link</span>
            <input id="quick_link_title">
            <input id="quick_link_url">
            <button id="submit-btn"><i class="fas fa-plus fa-fw tw-me-1"></i>Add</button>
            <button id="cancel-edit-btn" type="button" class="tw-d-none">Cancel</button>
        </form>
        <div id="quick-links-list" data-reorder-url="/group-settings/">
            <div class="tw-quick-link-item" data-link-id="1" draggable="true">
                <button class="tw-quick-link-edit" data-link-id="1" data-title="One" data-url="/one/">edit</button>
            </div>
            <div class="tw-quick-link-item" data-link-id="2" draggable="true"></div>
        </div>
    `;
}

function dragEvent(type) {
    const event = new Event(type, {bubbles: true, cancelable: true});
    Object.defineProperty(event, 'dataTransfer', {value: {effectAllowed: '', dropEffect: ''}});
    return event;
}

describe('site admin quick links', () => {
    beforeAll(() => {
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    beforeEach(() => {
        createDom();
        window.fetch = jest.fn(() => Promise.resolve({json: () => Promise.resolve({ok: true})}));
    });

    afterEach(() => {
        document.body.innerHTML = '';
        delete window.fetch;
    });

    test('edit fills the form and switches it to edit mode', () => {
        document.querySelector('.tw-quick-link-edit').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(document.getElementById('quick_link_title').value).toBe('One');
        expect(document.getElementById('quick_link_url').value).toBe('/one/');
        expect(document.getElementById('form-action').name).toBe('edit_quick_link');
        expect(document.getElementById('form-action').value).toBe('1');
        expect(document.getElementById('form-title').textContent).toBe('Edit link');
        expect(document.getElementById('submit-btn').textContent).toBe('Save');
        expect(document.getElementById('cancel-edit-btn').classList.contains('tw-d-none')).toBe(false);
    });

    test('cancel restores add mode', () => {
        document.querySelector('.tw-quick-link-edit').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));
        document.getElementById('cancel-edit-btn').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(document.getElementById('form-action').name).toBe('save_quick_link');
        expect(document.getElementById('form-action').value).toBe('1');
        expect(document.getElementById('form-title').textContent).toBe('Add new link');
        expect(document.getElementById('submit-btn').textContent).toBe('Add');
        expect(document.getElementById('cancel-edit-btn').classList.contains('tw-d-none')).toBe(true);
    });

    test('dragging reorder items and posts the resulting order', async () => {
        const list = document.getElementById('quick-links-list');
        const first = list.children[0];
        const second = list.children[1];
        second.getBoundingClientRect = () => ({top: 0, height: 10});

        first.dispatchEvent(dragEvent('dragstart'));
        const over = dragEvent('dragover');
        Object.defineProperty(over, 'clientY', {value: 8});
        second.dispatchEvent(over);
        first.dispatchEvent(dragEvent('dragend'));

        expect(Array.from(list.children).map(item => item.dataset.linkId)).toEqual(['2', '1']);
        expect(window.fetch).toHaveBeenCalledWith('/group-settings/', expect.objectContaining({
            method: 'POST',
            body: 'reorder_quick_links=1&order=["2","1"]',
        }));
        for (let index = 0; index < 4; index++) await Promise.resolve();
    });
});
