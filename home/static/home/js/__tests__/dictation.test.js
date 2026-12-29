/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const MODULE_PATH = path.join(__dirname, '..', 'dictation.js');

describe('survey description TinyASR dictation', () => {
    beforeAll(() => {
        const config = document.createElement('div');
        config.dataset.surveyDescriptionDictation = '';
        config.dataset.maxLength = '3000';
        config.innerHTML = '<div id="id_description" class="tw-richtext-input" contenteditable="true"></div>';
        config.querySelector('#id_description').getBoundingClientRect = () => ({
            left: 10, top: 20, right: 510, bottom: 120
        });
        document.body.appendChild(config);
        new Function(fs.readFileSync(MODULE_PATH, 'utf8'))();
    });

    test('enables only the marked survey description rich-text field', () => {
        const { isEditableField } = window.WikikracjaDictation;
        const text = document.createElement('input');
        const search = document.createElement('input');
        search.type = 'search';
        const password = document.createElement('input');
        password.type = 'password';
        const secret = document.createElement('input');
        secret.name = 'one_time_code';
        const textarea = document.createElement('textarea');
        const contenteditable = document.createElement('div');
        contenteditable.setAttribute('contenteditable', 'true');
        const disabled = document.createElement('textarea');
        disabled.disabled = true;
        const readonly = document.createElement('textarea');
        readonly.readOnly = true;

        expect(isEditableField(document.getElementById('id_description'))).toBe(true);
        expect(isEditableField(text)).toBe(false);
        expect(isEditableField(textarea)).toBe(false);
        expect(isEditableField(contenteditable)).toBe(false);
        const control = document.querySelector('.tw-dictation-control');
        expect(control).not.toBeNull();
        expect(control.hidden).toBe(false);
        expect(control.style.getPropertyValue('--tw-dictation-left')).toBe('462px');
        expect(control.style.getPropertyValue('--tw-dictation-top')).toBe('28px');
        expect(isEditableField(search)).toBe(false);
        expect(isEditableField(password)).toBe(false);
        expect(isEditableField(secret)).toBe(false);
        expect(isEditableField(disabled)).toBe(false);
        expect(isEditableField(readonly)).toBe(false);
    });

    test('inserts dictated text at the survey description selection and emits input', () => {
        const { insertText } = window.WikikracjaDictation;
        const editor = document.getElementById('id_description');
        editor.textContent = 'Dzień świata';
        const range = document.createRange();
        range.setStart(editor.firstChild, 6);
        range.setEnd(editor.firstChild, 12);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        const input = jest.fn();
        editor.addEventListener('input', input);

        insertText(editor, 'dobry');

        expect(editor.textContent).toBe('Dzień dobry');
        expect(input).toHaveBeenCalledTimes(1);
        expect(input.mock.calls[0][0].inputType).toBe('insertText');
    });

    test('respects the survey description max length', () => {
        const { insertText } = window.WikikracjaDictation;
        const editor = document.getElementById('id_description');
        editor.textContent = 'Hej ';
        const range = document.createRange();
        range.selectNodeContents(editor);
        range.collapse(false);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        document.querySelector('[data-survey-description-dictation]').dataset.maxLength = '8';

        insertText(editor, 'Wikikracja');

        expect(editor.textContent).toBe('Hej Wiki');
    });

    test('inserts plain text into a rich-text editor and dispatches input', () => {
        const { insertText } = window.WikikracjaDictation;
        const editor = document.createElement('div');
        editor.setAttribute('contenteditable', 'true');
        editor.textContent = 'Tekst';
        document.body.appendChild(editor);
        const range = document.createRange();
        range.selectNodeContents(editor);
        range.collapse(false);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        const input = jest.fn();
        editor.addEventListener('input', input);

        insertText(editor, ' nowy');

        expect(editor.textContent).toBe('Tekst nowy');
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
