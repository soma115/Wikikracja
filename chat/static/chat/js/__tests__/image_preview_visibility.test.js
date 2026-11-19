/**
 * @jest-environment jsdom
 *
 * Testy regresyjne widoczności kontenera podglądu obrazków w czacie.
 *
 * Bug: .image-preview-container ma klasę tw-d-none, która definiuje
 * `display: none !important`. Kod próbował pokazywać/chować
 * kontener przez `style.display = '' / 'none'`, co jest nadpisywane przez
 * `!important` z klasy. Skutek: podgląd obrazków przy dodawaniu oraz
 * istniejących załączników podczas edycji nie był widoczny, więc nie dało
 * się ich usunąć.
 *
 * Fix: używać `classList.remove('tw-d-none')` / `classList.add('tw-d-none')`.
 */

// ── wierna kopia logiki z domapi.js (synchronizować przy zmianie!) ─────────

const fs = require('fs');
const path = require('path');
const ejs = require('../ejs.min.js');

const templateSource = fs.readFileSync(path.join(__dirname, '..', 'templates.js'), 'utf8')
    .replace(/^import[^\n]+\n/gm, '').replace(/export const /g, 'const ');
const renderMessage = new Function('_', 'ejs', `${templateSource}; return Message;`)(text => text, ejs);
const domSource = fs.readFileSync(path.join(__dirname, '..', 'domapi.js'), 'utf8')
    .replace(/^import\s+[\s\S]*?from\s+['"][^'"]+['"];\s*/gm, '')
    .replace('export default class DomApi', 'class DomApi');
const DomApi = new Function('$', '$$', 'formatTime', 'Message', `${domSource}; return DomApi;`)(
    (selector, context = document) => context.querySelector(selector),
    (selector, context = document) => context.querySelectorAll(selector),
    ts => Number.isFinite(Number(ts)) ? `time-${ts}` : 'NaN:NaN',
    renderMessage
);

function loadEditingAttachments(previewContainer, previewDiv, attachments) {
    const api = new DomApi();
    api.getPreviewContainer = () => previewContainer;
    api.getPreviewDiv = () => previewDiv;
    api.loadEditingAttachments(1, attachments);
}

function clearFiles(previewContainer, previewDiv) {
    previewDiv.innerHTML = '';
    previewContainer.classList.add('tw-d-none');
}

// ── setup ──────────────────────────────────────────────────────────────────

function setupPreview() {
    document.body.innerHTML = `
        <div class='tw-image-preview-container tw-d-none'>
            <div class='tw-preview-images'></div>
        </div>
    `;
    return {
        previewContainer: document.querySelector('.tw-image-preview-container'),
        previewDiv: document.querySelector('.tw-preview-images'),
    };
}

beforeEach(() => { document.body.innerHTML = ''; });

// ── testy ──────────────────────────────────────────────────────────────────

test('loadEditingAttachments pokazuje kontener usuwając tw-d-none', () => {
    const { previewContainer, previewDiv } = setupPreview();
    loadEditingAttachments(previewContainer, previewDiv, { images: ['foo.jpg'] });
    expect(previewContainer.classList.contains('tw-d-none')).toBe(false);
    expect(previewDiv.children.length).toBe(1);
});

test('loadEditingAttachments chowa kontener gdy brak obrazków', () => {
    const { previewContainer, previewDiv } = setupPreview();
    loadEditingAttachments(previewContainer, previewDiv, { images: [] });
    expect(previewContainer.classList.contains('tw-d-none')).toBe(true);
    expect(previewDiv.children.length).toBe(0);
});

test('clearFiles czyści podgląd i chowa kontener', () => {
    const { previewContainer, previewDiv } = setupPreview();
    previewDiv.innerHTML = '<div class="tw-image-preview-wrapper">x</div>';
    clearFiles(previewContainer, previewDiv);
    expect(previewDiv.innerHTML).toBe('');
    expect(previewContainer.classList.contains('tw-d-none')).toBe(true);
});

const unsafeFilename = `folder' data-review='marker/image.webp`;

test('clearFiles records existing images for removal while editing', () => {
    document.body.innerHTML = `
        <input id="message-input" data-edit-message="7">
        <input id="file-input" type="file">
        <div class="tw-image-preview-container">
            <div class="tw-preview-images">
                <div class="tw-image-preview-wrapper">
                    <button class="tw-remove-existing-attachment" data-filename="old.webp"></button>
                </div>
            </div>
        </div>
    `;
    const api = new DomApi();

    api.clearFiles();

    expect(api.getRemovedAttachments()).toEqual(['old.webp']);
    expect(document.querySelector('.tw-preview-images').children).toHaveLength(0);
    expect(document.querySelector('.tw-image-preview-container').classList.contains('tw-d-none')).toBe(true);
});

function expectSafeImage(image, filename) {
    expect(image.hasAttribute('data-review')).toBe(false);
    const encoded = image.getAttribute('src').slice('/media/uploads/'.length);
    expect(encoded).not.toContain('/');
    expect(decodeURIComponent(encoded)).toBe(filename);
}

test('editing preview preserves filenames as data without injecting markup', () => {
    const { previewContainer, previewDiv } = setupPreview();
    loadEditingAttachments(previewContainer, previewDiv, { images: [unsafeFilename] });
    const image = previewDiv.querySelector('img');
    expectSafeImage(image, unsafeFilename);
    expect(image.dataset.filename).toBe(unsafeFilename);
    expect(previewDiv.querySelector('button').dataset.filename).toBe(unsafeFilename);
    expect(previewDiv.querySelectorAll('[data-review]')).toHaveLength(0);
});

test('live attachment updates encode filenames and do not inject attributes', () => {
    document.body.innerHTML = '<div class="tw-chat-message"><div class="tw-attachment-image-container"></div></div>';
    const api = new DomApi();
    api.getMessageDiv = () => document.querySelector('.tw-chat-message');
    api.updateMessageAttachments(1, { images: [unsafeFilename] });
    expectSafeImage(document.querySelector('img'), unsafeFilename);
    expect(api.getMessageAttachments(1)).toEqual({ images: [unsafeFilename] });
});

test('message edits preserve text and timestamp when the update omits them or has an invalid timestamp', () => {
    document.body.innerHTML = `
        <div class="tw-chat-message" data-message-id="1">
            <span class="tw-message-timestamp" data-message-id="1">12:30</span>
            <div class="tw-msg-text" data-raw="Original">Original</div>
        </div>
    `;
    const api = new DomApi();
    api.formatMessage = text => text;
    api.wrapExpandable = html => html;
    api.markOverflow = jest.fn();

    api.editMessageText(1, undefined, undefined);
    expect(document.querySelector('.tw-msg-text').textContent).toBe('Original');
    expect(document.querySelector('.tw-message-timestamp').textContent).toBe('12:30');

    api.editMessageText(1, 'Updated', Number.NaN);
    expect(document.querySelector('.tw-msg-text').textContent).toBe('Updated');
    expect(document.querySelector('.tw-message-timestamp').textContent).toBe('12:30');
});

test('initial message template safely renders attachment filenames', () => {
    document.body.innerHTML = renderMessage({
        own: false, message_id: 1, room_id: 1, reply_to: null,
        attachments: { images: [unsafeFilename] }, raw_message: '', message: '',
        username: 'user', latest_ts: '', edited: false, upvotes: 0, downvotes: 0,
        type: 'private', your_reactions: [], reactions: {}, read_by: [],
    });
    expectSafeImage(document.querySelector('.tw-attached-image'), unsafeFilename);
    expect(document.querySelector('.tw-attached-image').getAttribute('loading')).toBe('lazy');
});

test('optimistic messages eagerly load newly uploaded images', () => {
    document.body.innerHTML = '<div class="tw-chat-messages"></div>';
    const api = new DomApi();
    api.getMessagesDiv = () => document.querySelector('.tw-chat-messages');
    api.getMessageDiv = messageId => document.querySelector(`[data-message-id="${messageId}"]`);
    api.getVoteDiv = () => null;
    api.formatMessage = text => text;
    api.wrapExpandable = text => text;
    api.getRoomType = () => 'private';

    api.addMessage(
        1, null, null, '', 'temp-1', 'user', '', 0, 0, null, true, false,
        { images: ['uploaded.webp'] }, Date.now(), Date.now(),
        null, null, [], [], null, null, 'temp-1'
    );

    expect(document.querySelector('.tw-attached-image').getAttribute('loading')).toBe('eager');
});

test('initial message template marks messages unread on entry with the accent class', () => {
    document.body.innerHTML = renderMessage({
        own: false, unread_on_entry: true, message_id: 2, room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'Unread', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'private', your_reactions: [], reactions: {}, read_by: [],
    });
    expect(document.querySelector('.tw-chat-message').classList.contains('tw-chat-message--unread-on-entry')).toBe(true);
});
