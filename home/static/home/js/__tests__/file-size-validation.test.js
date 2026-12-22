/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'file-size-validation.js');

function loadScript() {
    const src = fs.readFileSync(SCRIPT_PATH, 'utf8');
    new Function(src)();
}

function createInput(files) {
    document.body.innerHTML = '<input id="upload" type="file" data-max-size-mb="2" data-max-size-error="Too large (max %s MB)">';
    const input = document.getElementById('upload');
    Object.defineProperty(input, 'files', {
        configurable: true,
        value: files,
    });
    return input;
}

describe('file size validation', () => {
    beforeEach(() => {
        window.wkOnReady = (callback) => callback();
        window.showToast = jest.fn();
        loadScript();
    });

    afterEach(() => {
        document.body.innerHTML = '';
        delete window.showToast;
    });

    test('rejects files above the configured decimal-megabyte limit', () => {
        const input = createInput([{name: 'large.bin', size: 2000001}]);
        window.initFileSizeValidation(document);
        input.dispatchEvent(new Event('change', {bubbles: true}));

        expect(window.showToast).toHaveBeenCalledWith('Too large (max 2 MB)');
        expect(input.value).toBe('');
        expect(input.classList.contains('is-invalid')).toBe(true);
    });

    test('accepts files within the limit and clears the invalid state', () => {
        const input = createInput([{name: 'small.bin', size: 2000000}]);
        input.classList.add('is-invalid');
        window.initFileSizeValidation(document);
        input.dispatchEvent(new Event('change', {bubbles: true}));

        expect(window.showToast).not.toHaveBeenCalled();
        expect(input.classList.contains('is-invalid')).toBe(false);
    });
});
