/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_PATH = path.join(__dirname, '..', 'dictation.js');

describe('chat TinyASR dictation', () => {
    let fullEditor;
    let embeddedEditor;
    let blockedEditor;

    beforeAll(() => {
        const fullComposer = document.createElement('div');
        fullComposer.className = 'tw-compose-box';
        fullComposer.innerHTML = '<div id="message-input" class="tw-message-input-rich" contenteditable="true"></div>';
        fullEditor = fullComposer.firstElementChild;
        fullEditor.getBoundingClientRect = () => ({ left: 10, top: 20, right: 510, bottom: 120 });
        document.body.appendChild(fullComposer);

        const embeddedChat = document.createElement('div');
        embeddedChat.className = 'tw-embedded-chat';
        embeddedChat.innerHTML = '<div class="tw-ec-wrapper"><div class="tw-compose-box"><div id="ec-input-42" class="tw-message-input-rich" contenteditable="true"></div></div></div>';
        embeddedEditor = embeddedChat.querySelector('#ec-input-42');
        embeddedEditor.getBoundingClientRect = () => ({ left: 10, top: 150, right: 520, bottom: 250 });
        document.body.appendChild(embeddedChat);

        const blockedChat = document.createElement('div');
        blockedChat.className = 'tw-embedded-chat';
        blockedChat.dataset.canPost = 'false';
        blockedChat.innerHTML = '<div class="tw-ec-wrapper"><div id="ec-input-blocked" class="tw-message-input-rich" contenteditable="true"></div></div>';
        blockedEditor = blockedChat.querySelector('#ec-input-blocked');
        document.body.appendChild(blockedChat);

        const source = fs.readFileSync(MODULE_PATH, 'utf8')
            .replace(/^import \* as tinyasr from '..\/..\/common\/js\/tinyasr\.js';\s*/m, '');
        const tinyasr = {
            TINYASR_RESAMPLER_SOURCE: '',
            TinyAsrEngine: class {},
            tinyAsrSupported: () => true,
            wordsText: (words) => (words || []).map((word, index) =>
                `${index && !word.join ? ' ' : ''}${word.text || ''}`
            ).join(''),
            applyEvents: (events, state) => {
                for (const event of events || []) {
                    if (event.type === 'commit') state.committedWords.push(...event.words);
                    else if (event.type === 'replace') state.committedWords = event.words || [];
                    else if (event.type === 'partial') state.partialWords = [...(event.open || []), ...(event.tail || [])];
                }
            },
        };
        new Function('tinyasr', source)(tinyasr);
    });

    test('accepts both chat composers and excludes unrelated or read-only fields', () => {
        const { isChatField } = window.WikikracjaDictation;
        const otherEditor = document.createElement('div');
        otherEditor.className = 'tw-message-input-rich';
        otherEditor.setAttribute('contenteditable', 'true');
        const textarea = document.createElement('textarea');

        expect(isChatField(fullEditor)).toBe(true);
        expect(isChatField(embeddedEditor)).toBe(true);
        expect(isChatField(blockedEditor)).toBe(false);
        expect(isChatField(otherEditor)).toBe(false);
        expect(isChatField(textarea)).toBe(false);
        expect(document.querySelector('.tw-dictation-control')).toBeNull();
    });

    test('shows a round control at the focused composer upper-right corner', () => {
        fullEditor.focus();
        const control = document.querySelector('.tw-dictation-control');

        expect(control).not.toBeNull();
        expect(control.hidden).toBe(false);
        expect(control.style.getPropertyValue('--tw-dictation-left')).toBe('462px');
        expect(control.style.getPropertyValue('--tw-dictation-top')).toBe('28px');

        embeddedEditor.focus();
        expect(document.querySelector('.tw-dictation-control').style.getPropertyValue('--tw-dictation-left')).toBe('472px');
        expect(document.querySelector('.tw-dictation-control').style.getPropertyValue('--tw-dictation-top')).toBe('158px');
    });

    test('inserts dictated text at the chat selection and emits input', () => {
        const { insertText } = window.WikikracjaDictation;
        fullEditor.textContent = 'Dzień świata';
        const range = document.createRange();
        range.setStart(fullEditor.firstChild, 6);
        range.setEnd(fullEditor.firstChild, 12);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        const input = jest.fn();
        fullEditor.addEventListener('input', input);

        insertText(fullEditor, 'dobry');

        expect(fullEditor.textContent).toBe('Dzień dobry');
        expect(input).toHaveBeenCalledTimes(1);
        expect(input.mock.calls[0][0].inputType).toBe('insertText');
    });

    test('respects the configured chat message length', () => {
        const { insertText } = window.WikikracjaDictation;
        window.SITE_SETTINGS = { messageMaxLength: 8 };
        fullEditor.textContent = 'Hej ';
        const range = document.createRange();
        range.selectNodeContents(fullEditor);
        range.collapse(false);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);

        insertText(fullEditor, 'Wikikracja');

        expect(fullEditor.textContent).toBe('Hej Wiki');
        delete window.SITE_SETTINGS;
    });

    test('inserts plain text into the embedded composer', () => {
        const { insertText } = window.WikikracjaDictation;
        embeddedEditor.textContent = 'Tekst';
        const range = document.createRange();
        range.selectNodeContents(embeddedEditor);
        range.collapse(false);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        const input = jest.fn();
        embeddedEditor.addEventListener('input', input);

        insertText(embeddedEditor, ' nowy');

        expect(embeddedEditor.textContent).toBe('Tekst nowy');
        expect(input).toHaveBeenCalledTimes(1);
    });

    test('joins TinyASR word events and replaces partial hypotheses', () => {
        const { applyEvents, wordsText } = window.WikikracjaDictation;
        const state = { committedWords: [], partialWords: [] };
        applyEvents([
            { type: 'commit', words: [{ text: 'Dzień' }] },
            { type: 'partial', open: [{ text: 'dobry' }], tail: [{ text: 'świecie', join: true }] }
        ], state);

        expect(wordsText([...state.committedWords, ...state.partialWords])).toBe('Dzień dobryświecie');
        expect(wordsText([{ text: 'dobry' }, { text: 'świecie', join: true }])).toBe('dobryświecie');
        applyEvents([{ type: 'replace', words: [{ text: 'Witaj' }] }], state);
        expect(wordsText(state.committedWords)).toBe('Witaj');
    });
});
