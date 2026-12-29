/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_PATH = path.join(__dirname, '..', 'tinyasr.js');

function loadFetchAsset() {
    const source = fs.readFileSync(MODULE_PATH, 'utf8')
        .replace(/^export /gm, '');
    return new Function(`${source}\nreturn fetchAsset;`)();
}

describe('shared TinyASR assets', () => {
    const originalFetch = global.fetch;
    const originalResponse = global.Response;

    afterEach(() => {
        jest.restoreAllMocks();
        global.fetch = originalFetch;
        global.Response = originalResponse;
        delete window.caches;
    });

    test('Cache API open failure falls back to a direct download', async () => {
        window.caches = {open: jest.fn().mockRejectedValue(new Error('quota'))};
        const bytes = new Uint8Array([1, 2, 3]).buffer;
        global.fetch = jest.fn().mockResolvedValue({
            ok: true,
            headers: {get: () => null},
            arrayBuffer: () => Promise.resolve(bytes),
        });

        const result = await loadFetchAsset()('/tinyasr.wasm');

        expect(new Uint8Array(result)).toEqual(new Uint8Array([1, 2, 3]));
        expect(global.fetch).toHaveBeenCalledTimes(1);
    });

    test('Cache API read and write failures do not block a direct download', async () => {
        window.caches = {
            open: jest.fn().mockResolvedValue({
                match: jest.fn().mockRejectedValue(new Error('unavailable')),
                put: jest.fn().mockRejectedValue(new Error('quota')),
            }),
        };
        global.Response = class {
            constructor() {}
        };
        const bytes = new Uint8Array([4, 5, 6]).buffer;
        global.fetch = jest.fn().mockResolvedValue({
            ok: true,
            headers: {get: () => null},
            arrayBuffer: () => Promise.resolve(bytes),
        });

        const result = await loadFetchAsset()('/model.gz');

        expect(new Uint8Array(result)).toEqual(new Uint8Array([4, 5, 6]));
        expect(global.fetch).toHaveBeenCalledTimes(1);
    });
});
