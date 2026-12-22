/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const SCRIPT_PATH = path.join(__dirname, '..', 'chat-config.js');

function loadScript() {
    new Function(fs.readFileSync(SCRIPT_PATH, 'utf8'))();
}

function mockJsonReader() {
    window.readJsonScript = jest.fn((id) => JSON.parse(document.getElementById(id).textContent));
}

afterEach(() => {
    document.body.innerHTML = '';
    delete window.readJsonScript;
    delete window.SITE_SETTINGS;
    delete window.TRANSLATIONS;
});

test('loads full chat configuration from JSON payloads', () => {
    document.body.innerHTML = `
        <script type="application/json" id="chat-message-max-length">700</script>
        <script type="application/json" id="chat-upload-max-size-mb">4</script>
        <script type="application/json" id="chat-upload-max-size-message">"Too large"</script>
        <script type="application/json" id="chat-translations">{"Send":"Send"}</script>
    `;
    mockJsonReader();

    loadScript();

    expect(window.SITE_SETTINGS).toEqual({messageMaxLength: 700, uploadImageMaxSizeMb: 4, uploadImageMaxSizeMessage: 'Too large'});
    expect(window.TRANSLATIONS).toEqual({Send: 'Send'});
});

test('loads embedded configuration only when the legacy contracts are undefined', () => {
    document.body.innerHTML = `
        <script type="application/json" id="ec-chat-message-max-length">300</script>
        <script type="application/json" id="ec-chat-upload-max-size-mb">2</script>
        <script type="application/json" id="ec-chat-upload-max-size-message">"Too large"</script>
        <script type="application/json" id="ec-chat-translations">{"Send":"Send"}</script>
    `;
    mockJsonReader();
    window.SITE_SETTINGS = {messageMaxLength: 900};

    loadScript();

    expect(window.SITE_SETTINGS).toEqual({messageMaxLength: 900});
    expect(window.TRANSLATIONS).toEqual({Send: 'Send'});
});
