/**
 * @file chat-core.js
 * Core chat functionality shared between chat.js and chat-embedded.js.
 * Pure rich-text functions live in /static/common/js/richtext-core.js and are
 * re-exported here so chat callers don't need to change their imports.
 */

import { _ } from './utility.js';

export {
    getInputHtml,
    updateCounter,
    formatMessage,
    handleEnterKey,
    initGlobalPasteImageHandler,
    insertPlainTextAtCaret,
} from '../../common/js/richtext-core.js';

const UPLOAD_IMAGE_MAX_SIZE_MB = (window.SITE_SETTINGS && window.SITE_SETTINGS.uploadImageMaxSizeMb) || 15;
export const UPLOAD_MAX_BYTES = UPLOAD_IMAGE_MAX_SIZE_MB * 1_000_000;
const UPLOAD_TIMEOUT_MS = 60_000;
const IMAGE_MAX_DIMENSION = 1280;
const IMAGE_WEBP_QUALITY = 0.75;

async function compressImage(file) {
    if (!file.type.startsWith('image/') || file.type === 'image/gif') return file;
    try {
        const bitmap = await createImageBitmap(file);
        const { width, height } = bitmap;
        const scale = Math.min(1, IMAGE_MAX_DIMENSION / Math.max(width, height));
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);
        canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        bitmap.close();
        return await new Promise((res, rej) =>
            canvas.toBlob(b => b ? res(new File([b], file.name.replace(/\.\w+$/, '.webp'), { type: 'image/webp' })) : rej(new Error('toBlob failed')), 'image/webp', IMAGE_WEBP_QUALITY)
        );
    } catch {
        return file;
    }
}

export async function uploadFiles(files, uploadUrl = '/chat/upload/', { compress = true } = {}) {
    if (!files || files.length === 0) {
        return { filenames: [] };
    }

    const formData = new FormData();
    const maxSizeMb = UPLOAD_MAX_BYTES / 1_000_000;
    const sizeMessage = (window.SITE_SETTINGS && window.SITE_SETTINGS.uploadImageMaxSizeMessage) || 'Image is too large (max %s MB).';
    for (let i = 0; i < files.length; i++) {
        const file = files[i];
        if (file.size > UPLOAD_MAX_BYTES) {
            const message = sizeMessage.replace('%s', maxSizeMb);
            if (window.showToast) window.showToast(message); else alert(message);
            continue;
        }
        // eslint-disable-next-line no-await-in-loop
        formData.append('images', compress ? await compressImage(file) : file);
    }

    return new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        const finish = (error, response) => {
            xhr.onload = xhr.onerror = xhr.ontimeout = xhr.onabort = null;
            if (error) reject(error); else resolve(response);
        };
        xhr.onload = () => {
            try {
                if (xhr.status < 200 || xhr.status >= 300) {
                    throw new Error(`Upload failed (HTTP ${xhr.status})`);
                }
                const response = JSON.parse(xhr.responseText);
                if (response?.error) throw new Error(response.error);
                if (!Array.isArray(response?.filenames) || !response.filenames.every(name => typeof name === 'string' && name.length > 0)) {
                    throw new Error('Invalid upload response');
                }
                finish(null, response);
            } catch (error) {
                finish(error);
            }
        };
        xhr.onerror = () => finish(new Error('Upload failed'));
        xhr.ontimeout = () => finish(new Error('Upload timed out'));
        xhr.onabort = () => finish(new Error('Upload aborted'));
        try {
            xhr.open('POST', uploadUrl, true);
            xhr.timeout = UPLOAD_TIMEOUT_MS;
            xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
            const csrfToken = window.getCSRFToken();
            if (csrfToken && new URL(uploadUrl, document.baseURI).origin === window.location.origin) {
                xhr.setRequestHeader('X-CSRFToken', csrfToken);
            }
            xhr.send(formData);
        } catch (error) {
            finish(error);
        }
    });
}

/**
 * Set reply target with preview
 * @param {number} message_id - Message ID being replied to
 * @param {string} username - Username of the message author
 * @param {string} snippet - Snippet of the message being replied to
 * @param {HTMLElement} previewEl - Reply preview container
 * @param {HTMLElement} previewTextEl - Reply preview text element
 * @returns {number} The message_id (for state management by caller)
 */
export function setReplyTarget(message_id, username, snippet, previewEl, previewTextEl) {
    if (previewEl && previewTextEl) {
        previewTextEl.textContent = snippet;
        previewEl.classList.remove('tw-d-none');
    }
    return message_id;
}

/**
 * Clear reply target
 * @param {HTMLElement} previewEl - Reply preview container
 * @returns {null} Returns null (for state management by caller)
 */
export function clearReplyTarget(previewEl) {
    if (previewEl) previewEl.classList.add('tw-d-none');
    return null;
}

/**
 * Buduje title łapki z opcjonalną listą nicków głosujących
 * (w pokojach zadań głosy są jawne — serwer dosyła upvoters/downvoters).
 * @param {string} label - Bazowy opis przycisku (np. _('Upvote'))
 * @param {Array<string>|undefined} voters - Nicki głosujących
 * @returns {string}
 */
export function voteButtonTitle(label, voters) {
    return voters && voters.length ? `${label}: ${voters.join(', ')}` : label;
}

/**
 * Create a delegated vote handler for message vote buttons
 * @param {Function} sendVote - Callback (eventName, messageId, isAdd) => void
 * @returns {Function} Event handler (e) => void
 */
export function createVoteHandler(sendVote) {
    return function(e) {
        const btn = e.target.closest('.tw-msg-vote');
        if (!btn) return;
        const eventName = btn.dataset.eventName;
        const messageId = btn.dataset.messageId;
        if (!eventName || !messageId) return;
        const isAdd = !btn.classList.contains('tw-active');
        sendVote(eventName, messageId, isAdd);
    };
}

/**
 * Create a delegated reaction handler for message reaction buttons
 * @param {Function} sendReaction - Callback (reaction, messageId) => void
 * @returns {Function} Event handler (e) => void
 */
export function createReactionHandler(sendReaction) {
    return function(e) {
        const btn = e.target.closest('.tw-reaction-btn');
        if (!btn) return;
        const reaction = btn.dataset.reaction;
        const messageId = btn.dataset.messageId;
        if (!reaction || !messageId) return;
        sendReaction(reaction, parseInt(messageId, 10));
    };
}

export function fitReactionPickerLabel(messageElement) {
    if (!messageElement) return;
    observeReactionPickerLabels(messageElement.closest('.tw-chat-messages'));

    const controls = messageElement.querySelector('[data-reaction-controls]');
    const summary = controls?.querySelector('[data-reaction-summary]');
    const picker = controls?.querySelector('[data-tw-toggle="dropdown"]');
    const label = picker?.querySelector('[data-reaction-label]');
    const dropdown = picker?.closest('.tw-dropdown');

    if (!controls || !summary || !picker || !label || !dropdown || dropdown.classList.contains('tw-d-none')) return;

    label.classList.remove('tw-d-none');
    const summaryRect = summary.getBoundingClientRect();
    const pickerRect = dropdown.getBoundingClientRect();
    const reactionRows = new Set(
        [...summary.querySelectorAll('.tw-reaction-btn[data-reaction]')]
            .map(reaction => Math.round(reaction.getBoundingClientRect().top))
    );
    const reactionsWrapped = reactionRows.size > 1;
    const pickerWrapped = summaryRect.height > 0 && pickerRect.top > summaryRect.bottom + 1;
    label.classList.toggle('tw-d-none', reactionsWrapped || pickerWrapped);
}

let reactionPickerResizeObserver = null;
const observedReactionContainers = new WeakSet();
let reactionPickerResizeFallbackInstalled = false;

function observeReactionPickerLabels(messagesContainer) {
    if (!messagesContainer) return;

    if (typeof ResizeObserver === 'function') {
        if (!reactionPickerResizeObserver) {
            reactionPickerResizeObserver = new ResizeObserver(entries => {
                for (const { target } of entries) {
                    target.querySelectorAll('.tw-chat-message').forEach(fitReactionPickerLabel);
                }
            });
        }
        if (!observedReactionContainers.has(messagesContainer)) {
            reactionPickerResizeObserver.observe(messagesContainer);
            observedReactionContainers.add(messagesContainer);
        }
        return;
    }

    if (!reactionPickerResizeFallbackInstalled) {
        window.addEventListener('resize', () => {
            document.querySelectorAll('.tw-chat-messages .tw-chat-message').forEach(fitReactionPickerLabel);
        });
        reactionPickerResizeFallbackInstalled = true;
    }
}

/**
 * Update reaction counts and visible summary buttons for a chat message.
 * @param {HTMLElement} messageElement - Rendered chat message
 * @param {Object} event - Reaction counts and optional current-user toggle state
 */
export function updateReactionUI(messageElement, event) {
    if (!messageElement) return;

    const summary = messageElement.querySelector('[data-reaction-summary]');
    const menuId = messageElement.querySelector('[data-tw-toggle="dropdown"][aria-controls]')?.getAttribute('aria-controls');
    const menu = (menuId && document.getElementById(menuId)) || messageElement.querySelector('.tw-dropdown-menu');
    const menuButtons = menu?.querySelectorAll('.tw-reaction-btn[data-reaction]') || [];
    const isOwnMessage = messageElement.classList.contains('tw-chat-message--own');

    for (const [key, value] of Object.entries(event.counts || {})) {
        const count = Number(value) || 0;
        const option = [...menuButtons].find(button => button.dataset.reaction === key);
        if (!option) continue;

        const optionCount = option.querySelector('.tw-reaction-count');
        if (optionCount) optionCount.textContent = count;

        let summaryButton = [...(summary?.querySelectorAll('.tw-reaction-btn[data-reaction]') || [])]
            .find(button => button.dataset.reaction === key);

        if (count > 0 && summary && !summaryButton) {
            summaryButton = document.createElement(isOwnMessage ? 'span' : 'button');
            summaryButton.className = isOwnMessage ? 'tw-reaction-btn tw-reaction-btn--readonly' : 'tw-reaction-btn';
            summaryButton.dataset.reaction = key;
            if (isOwnMessage) {
                summaryButton.setAttribute('aria-disabled', 'true');
            } else {
                summaryButton.type = 'button';
                summaryButton.dataset.messageId = option.dataset.messageId;
            }

            const icon = option.querySelector('i');
            if (icon) {
                const iconCopy = icon.cloneNode(true);
                iconCopy.classList.remove('tw-mt-1');
                summaryButton.appendChild(iconCopy);
            }

            const countElement = document.createElement('span');
            countElement.className = 'tw-reaction-count';
            summaryButton.appendChild(countElement);
            summaryButton.classList.toggle('tw-reaction-btn--active', option.classList.contains('tw-reaction-btn--active'));
            if (!isOwnMessage) {
                summaryButton.setAttribute('aria-pressed', option.getAttribute('aria-pressed') || 'false');
            }
            summary.appendChild(summaryButton);
        }

        if (count === 0) {
            summaryButton?.remove();
        } else if (summaryButton) {
            const label = option.querySelector('.tw-flex-1 > .tw-block')?.textContent.trim() || key;
            summaryButton.querySelector('.tw-reaction-count').textContent = count;
            summaryButton.title = `${label} — ${option.title}`;
            summaryButton.setAttribute('aria-label', `${label}: ${count}`);
        }
    }

    if (event.your_reaction != null && !isOwnMessage) {
        const active = event.added ?? false;
        messageElement.querySelectorAll('.tw-reaction-btn[data-reaction]').forEach(button => {
            if (button.dataset.reaction !== event.your_reaction) return;
            button.classList.toggle('tw-reaction-btn--active', active);
            button.setAttribute('aria-pressed', String(active));
        });
    }

    fitReactionPickerLabel(messageElement);
}

/**
 * Create a delegated reply handler for reply buttons
 * @param {Function} setReplyTarget - (messageId, username, snippet, previewEl, previewTextEl) => void
 * @param {HTMLElement} replyPreview - Reply preview container
 * @param {HTMLElement} replyPreviewText - Reply preview text element
 * @param {HTMLElement} inputEl - Message input element
 * @returns {Function} Event handler (e) => void
 */
export function createReplyHandler(setReplyTarget, replyPreview, replyPreviewText, inputEl) {
    return function(e) {
        const replyBtn = e.target.closest('.tw-reply-btn');
        if (!replyBtn) return;
        const messageId = replyBtn.dataset.messageId;
        const username = replyBtn.dataset.username;
        const snippet = replyBtn.dataset.snippet;
        if (!messageId) return;
        setReplyTarget(messageId, username, snippet, replyPreview, replyPreviewText);
        if (inputEl) inputEl.focus();
    };
}

export function createBookmarkHandler(toggleBookmark) {
    return async function(e) {
        const button = e.target.closest('.tw-bookmark-message');
        if (!button || button.disabled) return;
        const messageId = button.dataset.messageId;
        if (!/^\d+$/.test(String(messageId))) return;

        e.preventDefault();
        e.stopPropagation();
        button.disabled = true;

        try {
            const isBookmarked = await toggleBookmark(messageId);
            document.querySelectorAll(`.tw-bookmark-message[data-message-id="${messageId}"]`).forEach((bookmarkButton) => {
                const title = isBookmarked ? _('Remove bookmark') : _('Add bookmark');
                bookmarkButton.dataset.isBookmarked = String(isBookmarked);
                bookmarkButton.setAttribute('aria-pressed', String(isBookmarked));
                bookmarkButton.setAttribute('aria-label', title);
                bookmarkButton.title = title;
                const icon = bookmarkButton.querySelector('i');
                if (icon) icon.className = `${isBookmarked ? 'fas' : 'far'} fa-star`;
            });
        } catch (error) {
            console.error('toggle_message_bookmark failed:', error);
            window.showToast?.(_('Connection error.'));
        } finally {
            if (button.isConnected) button.disabled = false;
        }
    };
}

/**
 * Create a delegated edit handler for edit buttons
 * @param {Function} startEdit - (messageId, inputEl) => void
 * @param {HTMLElement} inputEl - Message input element
 * @returns {Function} Event handler (e) => void
 */
export function createEditHandler(startEdit, inputEl) {
    return function(e) {
        const editBtn = e.target.closest('.tw-edit-message');
        if (!editBtn) return;
        const messageId = editBtn.dataset.messageId;
        if (!messageId) return;
        startEdit(messageId, inputEl);
    };
}

/**
 * Create a delegated quote jump handler with built-in return button.
 * Handles both jumping to the quoted message and returning to the reply.
 * @param {HTMLElement|Function} containerOrGetter - Messages container or a getter function (for lazy resolution)
 * @returns {Function} Event handler (e) => void
 */
export function createQuoteJumpHandler(containerOrGetter) {
    let _sourceMessageId = null;
    const getContainer = typeof containerOrGetter === 'function'
        ? containerOrGetter
        : () => containerOrGetter;

    function showReturnBtn(targetMsg) {
        document.getElementById('msg-return-btn')?.remove();
        const btn = document.createElement('button');
        btn.id = 'msg-return-btn';
        btn.type = 'button';
        btn.innerHTML = '↙';
        btn.title = 'Wróć do odpowiedzi';
        (targetMsg.querySelector('.tw-chat-message-content') || targetMsg).appendChild(btn);
        requestAnimationFrame(() => btn.classList.add('tw-visible'));
        const container = getContainer();
        if (container) {
            let listenActive = false;
            setTimeout(() => { listenActive = true; }, 800);
            const onScroll = () => {
                if (!listenActive) return;
                if (container.scrollHeight - container.scrollTop - container.clientHeight < 60) {
                    btn.remove();
                    container.removeEventListener('scroll', onScroll);
                }
            };
            container.addEventListener('scroll', onScroll);
            btn._removeScroll = () => container.removeEventListener('scroll', onScroll);
        }
    }

    return function(e) {
        const retBtn = e.target.closest('#msg-return-btn');
        if (retBtn) {
            retBtn._removeScroll?.();
            retBtn.remove();
            if (_sourceMessageId) {
                const src = (getContainer() || document).querySelector(`.tw-chat-message[data-message-id="${_sourceMessageId}"]`);
                src?.scrollIntoView({ behavior: 'smooth', block: 'center' });
                _sourceMessageId = null;
            }
            return;
        }

        const jumpBtn = e.target.closest('.tw-msg-quote-jump') || e.target.closest('.tw-msg-quote');
        if (!jumpBtn) return;
        const targetId = jumpBtn.dataset.targetId || jumpBtn.dataset.replyId
            || jumpBtn.closest('.tw-msg-quote')?.dataset.replyId;
        if (!targetId) return;
        const currentMsg = jumpBtn.closest('.tw-chat-message');
        if (currentMsg) _sourceMessageId = currentMsg.dataset.messageId;
        const container = getContainer();
        const targetMsg = container?.querySelector(`.tw-chat-message[data-message-id="${targetId}"]`)
            || document.querySelector(`.tw-chat-message[data-message-id="${targetId}"]`);
        if (targetMsg) {
            targetMsg.scrollIntoView({ behavior: 'smooth', block: 'center' });
            targetMsg.classList.remove('tw-msg-highlighted');
            void targetMsg.offsetWidth;
            targetMsg.classList.add('tw-msg-highlighted');
            setTimeout(() => targetMsg.classList.remove('tw-msg-highlighted'), 2000);
            showReturnBtn(targetMsg);
        }
    };
}

/**
 * Create delegated handlers for copy room/message link buttons
 * @param {Function} copyRoomLink - (roomId, button) => void
 * @param {Function} copyMessageLink - (roomId, messageId, button) => void
 * @returns {Object} { roomLinkHandler, messageLinkHandler }
 */
export function createCopyLinkHandler(copyRoomLink, copyMessageLink) {
    return {
        roomLinkHandler: function(e) {
            const btn = e.target.closest('.tw-copy-room-url');
            if (!btn) return;
            const roomId = btn.dataset.roomId;
            if (!roomId) return;
            copyRoomLink(roomId, btn);
        },
        messageLinkHandler: function(e) {
            const btn = e.target.closest('.tw-copy-message-url');
            if (!btn) return;
            const roomId = btn.dataset.roomId;
            const messageId = btn.dataset.messageId;
            if (!roomId || !messageId) return;
            copyMessageLink(roomId, messageId, btn);
        }
    };
}

/**
 * Create a delegated history handler for history buttons
 * @param {Function} showHistory - (messageId) => void
 * @returns {Function} Event handler (e) => void
 */
export function createHistoryHandler(showHistory) {
    return function(e) {
        const btn = e.target.closest('.tw-show-history');
        if (!btn) return;
        const messageId = btn.dataset.messageId;
        if (!messageId) return;
        showHistory(messageId);
    };
}

/**
 * Create a file upload handler for file inputs
 * @param {Function} handleFiles - (files, previewContainer, previewImagesDiv) => void
 * @param {HTMLElement} previewContainer - Preview container element
 * @param {HTMLElement} previewImagesDiv - Preview images container
 * @returns {Function} Event handler (e) => void
 */
export function createFileUploadHandler(handleFiles, previewContainer, previewImagesDiv) {
    return function(e) {
        if (!e.target.classList.contains('tw-file-input')) return;
        const files = e.target.files;
        if (!files || files.length === 0) return;
        handleFiles(files, previewContainer, previewImagesDiv);
    };
}

/**
 * Open a fullscreen image viewer lightbox.
 * @param {string[]} srcs - Array of image URLs to display
 * @param {number} [startIndex=0] - Index of the first image to show
 */
export function openBigImage(srcs, startIndex = 0) {
    document.getElementById('image-viewer-overlay')?.remove();

    const overlay = document.createElement('div');
    overlay.id = 'image-viewer-overlay';
    overlay.className = 'tw-image-viewer-overlay';
    overlay.innerHTML = `
        <button class="tw-image-viewer-close" aria-label="Close">&times;</button>
        <button class="tw-image-viewer-nav tw-image-viewer-prev" aria-label="Previous">&#10094;</button>
        <button class="tw-image-viewer-nav tw-image-viewer-next" aria-label="Next">&#10095;</button>
        <div class="tw-image-viewer-container">
            <img class="tw-image-viewer-img" src="" alt="">
        </div>
        <div class="tw-image-viewer-counter"></div>
    `;
    document.body.appendChild(overlay);
    document.body.classList.add('tw-modal-open');

    let currentIndex = startIndex;
    const imgEl = overlay.querySelector('.tw-image-viewer-img');
    const counterEl = overlay.querySelector('.tw-image-viewer-counter');
    const prevBtn = overlay.querySelector('.tw-image-viewer-prev');
    const nextBtn = overlay.querySelector('.tw-image-viewer-next');

    function show(index) {
        currentIndex = (index + srcs.length) % srcs.length;
        imgEl.src = srcs[currentIndex];
        const multi = srcs.length > 1;
        counterEl.textContent = multi ? `${currentIndex + 1} / ${srcs.length}` : '';
        prevBtn.classList.toggle('tw-d-none', !multi);
        nextBtn.classList.toggle('tw-d-none', !multi);
    }

    function close() {
        document.removeEventListener('keydown', onKey);
        overlay.remove();
        document.body.classList.remove('tw-modal-open');
    }

    function onKey(e) {
        if (e.key === 'Escape') close();
        if (e.key === 'ArrowLeft') show(currentIndex - 1);
        if (e.key === 'ArrowRight') show(currentIndex + 1);
    }

    overlay.querySelector('.tw-image-viewer-close').addEventListener('click', close);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
    prevBtn.addEventListener('click', (e) => { e.stopPropagation(); show(currentIndex - 1); });
    nextBtn.addEventListener('click', (e) => { e.stopPropagation(); show(currentIndex + 1); });
    document.addEventListener('keydown', onKey);

    show(currentIndex);
}

/**
 * Initialize the rich-text formatting toolbar (B / I / U buttons).
 * Uses event delegation so it works for dynamically rendered rooms.
 * Prevents mousedown focus-theft so selection is preserved when clicking buttons.
 *
 * @param {Document|HTMLElement} root - Delegation root (document for main chat, container for embedded)
 * @param {HTMLElement|Function} inputEl - The contenteditable input, or a getter () => element
 * @returns {{ updateToolbarState: Function }}
 */
export function initFormattingToolbar(root, inputEl) {
    const resolveInput = typeof inputEl === 'function' ? inputEl : () => inputEl;

    function updateToolbarState() {
        root.querySelectorAll('.tw-fmt-btn[data-cmd]').forEach(btn => {
            btn.classList.toggle('tw-active', document.queryCommandState(btn.dataset.cmd));
        });
    }

    function onMouseDown(e) {
        if (e.target.closest('.tw-fmt-btn[data-cmd]')) e.preventDefault();
    }

    function onClick(e) {
        const btn = e.target.closest('.tw-fmt-btn[data-cmd]');
        if (!btn) return;
        document.execCommand(btn.dataset.cmd);
        updateToolbarState();
    }

    function onSelectionChange() {
        const el = resolveInput();
        if (el && document.activeElement === el) updateToolbarState();
    }

    root.addEventListener('mousedown', onMouseDown);
    root.addEventListener('click', onClick);
    document.addEventListener('selectionchange', onSelectionChange);

    // dispose jest potrzebne tylko konsumentowi document-level (handlers.js —
    // pełna strona czatu przy unmount); embedded chat wiąże się na kontenerze,
    // który umiera razem z nim i sprząta GC.
    function dispose() {
        root.removeEventListener('mousedown', onMouseDown);
        root.removeEventListener('click', onClick);
        document.removeEventListener('selectionchange', onSelectionChange);
    }

    return { updateToolbarState, dispose };
}

/**
 * Create a delegated click handler that opens the image viewer
 * when user clicks an .attached-image inside .attachment-image-container.
 * @returns {Function} click event handler
 */
export function createImageClickHandler() {
    return function(e) {
        const img = e.target.closest('.tw-attached-image');
        if (!img) return;
        const container = img.closest('.tw-attachment-image-container');
        if (!container) return;
        const images = Array.from(container.querySelectorAll('.tw-attached-image'));
        openBigImage(images.map(i => i.src), images.indexOf(img));
    };
}

export function initMentionSuggestion(inputEl, getRoomId) {
    if (!inputEl) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tw-dropdown-item tw-border tw-border-solid tw-border-subtle tw-rounded-card tw-d-none';
    inputEl.after(button);
    let suggestedUser = null;
    let timer;
    let generation = 0;

    function currentMention() {
        const selection = window.getSelection();
        const node = selection?.anchorNode;
        if (!selection?.isCollapsed || !node || node.nodeType !== Node.TEXT_NODE || !inputEl.contains(node)) return null;
        const before = node.textContent.slice(0, selection.anchorOffset);
        const match = before.match(/(?:^|[^\p{L}\p{N}_])@([\p{L}\p{N}_@.+-]*)$/u);
        return match ? { node, end: selection.anchorOffset, query: match[1] } : null;
    }

    function hide() {
        generation++;
        clearTimeout(timer);
        suggestedUser = null;
        button.classList.add('tw-d-none');
    }

    function accept() {
        const mention = currentMention();
        if (!mention || !suggestedUser || suggestedUser.query !== mention.query || suggestedUser.roomId !== getRoomId()) return;
        const range = document.createRange();
        range.setStart(mention.node, mention.end - mention.query.length - 1);
        range.setEnd(mention.node, mention.end);
        range.deleteContents();
        const inserted = document.createTextNode(`@${suggestedUser.username}\u00a0`);
        range.insertNode(inserted);
        hide();
        inputEl.focus();
        range.setStart(inserted, inserted.length);
        range.collapse(true);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        inputEl.dispatchEvent(new InputEvent('input', { bubbles: true }));
    }

    inputEl.addEventListener('input', () => {
        hide();
        const mention = currentMention();
        const roomId = getRoomId();
        if (!mention || !roomId || mention.query.length > 64) return;
        const { query } = mention;
        const request = generation;
        timer = setTimeout(async () => {
            try {
                const response = await fetch(`/chat/api/room/${roomId}/mention/?q=${encodeURIComponent(query)}`);
                if (!response.ok) return;
                const { user } = await response.json();
                if (request !== generation || !inputEl.isConnected || getRoomId() !== roomId || document.activeElement !== inputEl || currentMention()?.query !== query || !user) return;
                suggestedUser = { ...user, query, roomId };
                button.textContent = `${user.name} (@${user.username})`;
                button.classList.remove('tw-d-none');
            } catch {
                if (request === generation) hide();
            }
        }, 150);
    });

    inputEl.addEventListener('blur', hide);
    inputEl.addEventListener('keydown', (event) => {
        if (button.classList.contains('tw-d-none')) return;
        if (event.key === 'Escape') { hide(); return; }
        if (event.key === 'Tab' && !event.shiftKey) { event.preventDefault(); accept(); }
    });
    button.addEventListener('pointerdown', (event) => event.preventDefault());
    button.addEventListener('click', accept);
}
