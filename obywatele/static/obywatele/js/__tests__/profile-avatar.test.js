/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'profile-avatar.js');

describe('profile avatar upload', () => {
    beforeAll(() => {
        new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
    });

    beforeEach(() => {
        window.FileReader = function FileReaderMock() {
            this.readAsDataURL = () => {
                this.result = 'data:image/png;base64,mock';
                this.onload({target: this});
            };
        };
        document.body.innerHTML = `
            <form id="avatar-form">
                <input type="file" id="avatar-input">
                <div id="avatar-wrap"><span id="avatar-img">placeholder</span></div>
            </form>
        `;
        document.getElementById('avatar-form').submit = jest.fn();
    });

    afterEach(() => {
        document.body.innerHTML = '';
    });

    test('clicking the avatar wrapper opens the hidden file input', () => {
        const input = document.getElementById('avatar-input');
        input.click = jest.fn();

        document.getElementById('avatar-wrap').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));

        expect(input.click).toHaveBeenCalledTimes(1);
    });

    test('selecting a file submits the form and prepares a preview image', async () => {
        const input = document.getElementById('avatar-input');
        const file = new File(['avatar'], 'avatar.png', {type: 'image/png'});
        Object.defineProperty(input, 'files', {configurable: true, value: [file]});

        input.dispatchEvent(new Event('change', {bubbles: true}));

        expect(document.getElementById('avatar-form').submit).toHaveBeenCalledTimes(1);
        expect(document.getElementById('avatar-img').tagName).toBe('IMG');
        expect(document.getElementById('avatar-img').src).toBe('data:image/png;base64,mock');
    });
});
