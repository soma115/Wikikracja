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
const coreSource = fs.readFileSync(path.join(__dirname, '..', 'chat-core.js'), 'utf8');
const reactionLabelSource = coreSource.match(/^export function fitReactionPickerLabel\([\s\S]*?^\}/m)[0].replace(/^export /, '');
const reactionUiSource = coreSource.match(/^export function updateReactionUI\([\s\S]*?^\}/m)[0].replace(/^export /, '');
const createReactionHelpers = new Function('observeReactionPickerLabels',
    `${reactionLabelSource}; ${reactionUiSource}; return { fitReactionPickerLabel, updateReactionUI };`
);
const reactionHelpers = createReactionHelpers(() => {});
const { fitReactionPickerLabel, updateReactionUI } = reactionHelpers;
const domSource = fs.readFileSync(path.join(__dirname, '..', 'domapi.js'), 'utf8')
    .replace(/^import\s+[\s\S]*?from\s+['"][^'"]+['"];\s*/gm, '')
    .replace('export default class DomApi', 'class DomApi');
const DomApi = new Function('$', '$$', 'formatTime', 'Message', 'fitReactionPickerLabel', `${domSource}; return DomApi;`)(
    (selector, context = document) => context.querySelector(selector),
    (selector, context = document) => context.querySelectorAll(selector),
    ts => Number.isFinite(Number(ts)) ? `time-${ts}` : 'NaN:NaN',
    renderMessage,
    fitReactionPickerLabel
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

test('message template renders all reaction options and their counts in a dropdown', () => {
    document.body.innerHTML = renderMessage({
        own: false, message_id: 3, room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'Argument', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'public',
        your_reactions: ['strawman'],
        reactions: { solid_reasoning: 2, strawman: 1 },
        read_by: [],
    });

    const options = [...document.querySelectorAll('.tw-dropdown-menu .tw-reaction-btn[data-reaction]')];
    expect(options.map(option => option.dataset.reaction)).toEqual([
        'solid_reasoning', 'changes_opinion', 'logical_fallacy', 'missing_evidence',
        'emotional_manipulation', 'strawman', 'one_sided',
    ]);
    expect(options.map(option => option.querySelector('.tw-reaction-count').textContent)).toEqual(['2', '0', '0', '0', '0', '1', '0']);
    expect(options.find(option => option.dataset.reaction === 'strawman').getAttribute('aria-pressed')).toBe('true');

    const picker = document.querySelector('[data-reaction-controls] .tw-dropdown > button');
    expect(picker.getAttribute('aria-label')).toBe('Reactions');
    expect(picker.querySelector('[data-reaction-label]').textContent).toBe('Reactions');
    expect([...picker.querySelectorAll('i')].map(icon => icon.classList[1])).toEqual(['fa-comment-dots', 'fa-chevron-down']);

    const summaries = [...document.querySelectorAll('[data-reaction-summary] .tw-reaction-btn')];
    expect(summaries.map(button => button.dataset.reaction)).toEqual(['solid_reasoning', 'strawman']);
    expect(summaries[0].querySelector('i').classList.contains('fa-brain')).toBe(true);
    expect(summaries[1].getAttribute('aria-pressed')).toBe('true');
    const metadataRow = document.querySelector('.tw-msg-meta-row');
    const metadataChildren = [...metadataRow.children];
    const votesReadRow = metadataRow.querySelector('[data-votes-read-row]');
    const reactionRow = metadataRow.querySelector('[data-reaction-controls]');
    const voteControls = votesReadRow.firstElementChild;
    const voteChildren = [...voteControls.children];
    const reactionChildren = [...reactionRow.children];
    const upvoteIndex = voteChildren.indexOf(voteControls.querySelector('[data-event-name="upvote"]'));
    const downvoteIndex = voteChildren.indexOf(voteControls.querySelector('[data-event-name="downvote"]'));
    const reactionSummaryIndex = reactionChildren.indexOf(reactionRow.querySelector('[data-reaction-summary]'));
    const dropdownIndex = reactionChildren.indexOf(reactionRow.querySelector('.tw-dropdown'));
    const readCount = votesReadRow.querySelector('.tw-read-by-toggle');
    expect(upvoteIndex).toBe(0);
    expect(downvoteIndex).toBe(1);
    expect(metadataChildren[0]).toBe(votesReadRow);
    expect(metadataChildren[1]).toBe(reactionRow);
    expect(readCount.parentElement).toBe(votesReadRow);
    expect(readCount.classList.contains('tw-ms-auto')).toBe(true);
    expect(reactionSummaryIndex).toBe(0);
    expect(reactionSummaryIndex).toBeLessThan(dropdownIndex);
});

test('reaction picker hides its label only when it wraps below the reaction icons', () => {
    document.body.innerHTML = renderMessage({
        own: false, message_id: 6, room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'Argument', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'public',
        your_reactions: [], reactions: { solid_reasoning: 1, strawman: 1 }, read_by: [],
    });
    const message = document.querySelector('.tw-chat-message');
    const summary = message.querySelector('[data-reaction-summary]');
    const picker = message.querySelector('[data-reaction-controls] .tw-dropdown');
    const label = picker.querySelector('[data-reaction-label]');
    const reactionButtons = [...summary.querySelectorAll('.tw-reaction-btn[data-reaction]')];
    const summaryRect = jest.spyOn(summary, 'getBoundingClientRect').mockReturnValue({
        top: 100, bottom: 130, height: 30,
    });
    const pickerRect = jest.spyOn(picker, 'getBoundingClientRect').mockReturnValue({
        top: 134, bottom: 164, height: 30,
    });
    const reactionRects = reactionButtons.map(button => jest.spyOn(button, 'getBoundingClientRect').mockReturnValue({
        top: 100, bottom: 130, height: 30,
    }));

    fitReactionPickerLabel(message);
    expect(label.classList.contains('tw-d-none')).toBe(true);
    expect(picker.querySelector('button').getAttribute('aria-label')).toBe('Reactions');

    pickerRect.mockReturnValue({ top: 100, bottom: 130, height: 30 });
    reactionRects[1].mockReturnValue({ top: 134, bottom: 164, height: 30 });
    fitReactionPickerLabel(message);
    expect(label.classList.contains('tw-d-none')).toBe(true);

    reactionRects[1].mockReturnValue({ top: 100, bottom: 130, height: 30 });
    fitReactionPickerLabel(message);
    expect(label.classList.contains('tw-d-none')).toBe(false);

    summaryRect.mockRestore();
    pickerRect.mockRestore();
    reactionRects.forEach(rect => rect.mockRestore());
});

test('live reaction updates show and remove the separate reaction icon', () => {
    document.body.innerHTML = renderMessage({
        own: false, message_id: 4, room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'Argument', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'private',
        your_reactions: [], reactions: {}, read_by: [],
    });
    const message = document.querySelector('.tw-chat-message');
    const reactionMenu = message.querySelector('.tw-dropdown-menu');
    document.body.appendChild(reactionMenu);

    updateReactionUI(message, {
        counts: { solid_reasoning: 1 },
        your_reaction: 'solid_reasoning',
        added: true,
    });

    const summary = message.querySelector('[data-reaction-summary]');
    const iconButton = summary.querySelector('.tw-reaction-btn[data-reaction="solid_reasoning"]');
    expect(iconButton).not.toBeNull();
    expect(iconButton.querySelector('.tw-reaction-count').textContent).toBe('1');
    expect(iconButton.classList.contains('tw-reaction-btn--active')).toBe(true);
    expect(reactionMenu.querySelector('[data-reaction="solid_reasoning"] .tw-reaction-count').textContent).toBe('1');

    updateReactionUI(message, {
        counts: { solid_reasoning: 0 },
        your_reaction: 'solid_reasoning',
        added: false,
    });

    expect(summary.querySelector('.tw-reaction-btn[data-reaction="solid_reasoning"]')).toBeNull();
    expect(reactionMenu.querySelector('[data-reaction="solid_reasoning"] .tw-reaction-count').textContent).toBe('0');
});

test('own messages show existing reactions read-only without a reaction menu', () => {
    document.body.innerHTML = renderMessage({
        own: true, message_id: 5, room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'My message', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'public',
        your_reactions: [], reactions: { solid_reasoning: 2 }, read_by: [],
    });
    const message = document.querySelector('.tw-chat-message');
    const picker = message.querySelector('.tw-dropdown');
    const badge = message.querySelector('[data-reaction-summary] [data-reaction="solid_reasoning"]');

    expect(picker.classList.contains('tw-d-none')).toBe(true);
    expect(badge.tagName).toBe('SPAN');
    expect(badge.getAttribute('aria-disabled')).toBe('true');
    expect(badge.dataset.messageId).toBeUndefined();
    expect(badge.querySelector('.tw-reaction-count').textContent).toBe('2');

    updateReactionUI(message, {
        counts: { solid_reasoning: 3, strawman: 1 },
    });

    expect(badge.querySelector('.tw-reaction-count').textContent).toBe('3');
    const newBadge = message.querySelector('[data-reaction-summary] [data-reaction="strawman"]');
    expect(newBadge.tagName).toBe('SPAN');
    expect(newBadge.getAttribute('aria-disabled')).toBe('true');
    expect(newBadge.dataset.messageId).toBeUndefined();
    expect(newBadge.querySelector('.tw-reaction-count').textContent).toBe('1');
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

test('own messages have a bookmark button alongside reply and copy link', () => {
    document.body.innerHTML = renderMessage({
        own: true, is_bookmarked: true, message_id: 5, room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'Own message', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'public', your_reactions: [], reactions: {}, read_by: [],
    });
    const message = document.querySelector('.tw-chat-message');
    const actions = [...message.querySelectorAll('.tw-reply-btn, .tw-bookmark-message, .tw-copy-message-url')];

    expect(actions.map(button => button.classList.contains('tw-reply-btn') ? 'reply' : button.classList.contains('tw-bookmark-message') ? 'bookmark' : 'copy'))
        .toEqual(['reply', 'copy', 'bookmark']);
    expect(actions[2].disabled).toBe(false);
    expect(actions[2].getAttribute('aria-pressed')).toBe('true');
    expect(actions[2].querySelector('i').classList.contains('fas')).toBe(true);
});

test('optimistic messages cannot be bookmarked before the server assigns an id', () => {
    document.body.innerHTML = renderMessage({
        own: true, message_id: 'temp-1', room_id: 1, reply_to: null,
        attachments: {}, raw_message: '', message: 'Pending message', username: 'user', latest_ts: '',
        edited: false, upvotes: 0, downvotes: 0, type: 'public', your_reactions: [], reactions: {}, read_by: [],
    });

    expect(document.querySelector('.tw-bookmark-message').disabled).toBe(true);
});
