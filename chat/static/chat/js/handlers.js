/**
 * @file
 * Event handlers module for chat UI interactions.
 *
 * Architektura lifecycle (hx-boost): moduł ES ewaluuje się raz na dokument,
 * a podmiana <body> nie re-ewaluuje go. Dlatego:
 *  — wszystkie listenery są delegowane na document, ale podpinane wyłącznie
 *    na czas mountu strony czatu (attach/detach przez rejestr listenChat) —
 *    embedded chat używa tych samych klas akcji (.tw-send-message, .tw-fmt-btn…),
 *    więc delegacja aktywna poza /chat/ powodowałaby podwójne akcje;
 *  — jednorazowa inicjalizacja zależna od serwerowego DOM (stan kategorii,
 *    archiwa, obserwator breadcrumb) uruchamia się per mount — wykrywany
 *    niezależnym MutationObserverem, jak w chat.js i chat-embedded.js.
 */

import {
    clearReplyTarget,
    createBookmarkHandler,
    createEditHandler,
    createHistoryHandler,
    createImageClickHandler,
    createQuoteJumpHandler,
    createReactionHandler,
    createReplyHandler,
    createVoteHandler,
    handleEnterKey,
    initFormattingToolbar,
    initGlobalPasteImageHandler,
    insertPlainTextAtCaret,
} from './chat-core.js';
import {
    copyMessageLink,
    copyRoomLink,
    cancelInitialRoomPreview,
    getCurrentRoomId,
    navigateToRoom,
    navigateToRoomList,
    onMessageHistory,
    onSubmitMessage,
    onToggleNotifications,
    onToggleReaction,
    onToggleSeen,
    onUpdateVote,
    setReplyTarget
} from './chat.js';
import DomApi from './domapi.js';
import { $, $$, _, mobileMedia, toggleMessageBookmark } from './utility.js';

/**
 * DOM API instance for UI operations — DomApi jest bezstanowy (czyste kwerendy
 * na aktualnym dokumencie), więc jedna instancja na czas życia modułu wystarczy.
 * @type {DomApi}
 */
const DOM_API = new DomApi();

const MSG_MAX = () => window.SITE_SETTINGS?.messageMaxLength ?? 500;

// ── Rejestracja listenerów per mount ────────────────────────────────────────
// Wszystkie listenery tego modułu dotyczą WYŁĄCZNIE pełnej strony czatu.
// Osadzony czat (chat-embedded.js) używa tych samych klas (.tw-send-message,
// .tw-fmt-btn, .tw-anonymous-toggle, .tw-file-input…), więc delegacja aktywna
// poza /chat/ powodowałaby podwójne akcje na stronach z embedded chat.
// Dlatego listenery podpinamy tylko na czas mountu strony czatu.
const chatPageListeners = [];
function listenChat(type, handler, options) {
    chatPageListeners.push([type, handler, options]);
}

function attachChatPageListeners() {
    for (const [type, handler, options] of chatPageListeners) {
        document.addEventListener(type, handler, options);
    }
}

function detachChatPageListeners() {
    for (const [type, handler, options] of chatPageListeners) {
        document.removeEventListener(type, handler, options);
    }
}


/**
 * Jawny stan "brak wyników wyszukiwania" — pusta lista bez komunikatu to
 * pusty ekran. Notka ląduje w #room-list obok .room-list-groups; gdy jest
 * widoczna, CSS (:has) chowa drzewo kategorii i płaską listę.
 * Tekst przez textContent (defense-in-depth).
 */
function updateSearchEmptyState(query) {
    const list = document.getElementById('room-list');
    if (!list) return;
    const anyMatch = [...document.querySelectorAll('.tw-room-link[data-room-id]')]
        .some(link => !link.classList.contains('tw-room-link--search-filtered-out'));
    const show = query !== '' && !anyMatch;
    let note = document.getElementById('chat-no-search-results');
    if (show && !note) {
        note = document.createElement('div');
        note.id = 'chat-no-search-results';
        note.className = 'tw-chat-no-search-results';
        const icon = document.createElement('i');
        icon.className = 'fas fa-magnifying-glass tw-chat-no-room-icon';
        icon.setAttribute('aria-hidden', 'true');
        const text = document.createElement('p');
        text.className = 'tw-chat-no-room-text';
        text.textContent = _('No rooms match the search.');
        note.append(icon, text);
        list.appendChild(note);
    } else if (!show) {
        note?.remove();
    }
}

function updateCounter(text) {
    const remaining = MSG_MAX() - text.length;
    const counterVal = $('#msg-counter-val');
    if (!counterVal) return;
    counterVal.textContent = remaining;
    const row = $('#msg-counter');
    if (!row) return;
    window.applyCounterState(row, remaining);
    $('.tw-compose-box')?.classList.toggle('tw-compose-box--error', remaining <= 0);
    const sendBtn = $('.tw-send-message');
    if (sendBtn) sendBtn.disabled = remaining <= 0;
}

const showToast = (message) => window.showToast(message);

// ── Once-ever: globalny paste obrazków (wewnętrznie idempotentny, współdzielony
// z embedded chat). Toolbar NIE może być once-ever: embedded chat używa tych
// samych .tw-fmt-btn[data-cmd], więc document-level click wykonywałby
// execCommand drugi raz — rejestrujemy go per mount (init/teardown niżej).
initGlobalPasteImageHandler();
let toolbarHandle = null;
function updateToolbarState() {
    toolbarHandle?.updateToolbarState();
}

// Tailwind dropdowns auto-inicjalizuja sie po data-tw-toggle;
// room-link__chevron uzywa data-tw-dropdown-fixed zeby wyjsc poza overflow:hidden.

// Update counter on input; no auto-resize needed for contenteditable
listenChat('input', (e) => {
    if (e.target.id === 'message-input') {
        const el = e.target;
        const text = el.isContentEditable ? (el.textContent || '') : el.value;
        updateCounter(text);
    }
});

function autoResizeTextarea(textarea) {
    textarea.style.setProperty('--textarea-height', 'auto');
    textarea.style.setProperty('--textarea-height', Math.min(textarea.scrollHeight, 120) + 'px');
}

// Paste interception: strip HTML and truncate if over limit.
// For contenteditable, insertPlainTextAtCaret turns \n into explicit <br> nodes
// (bypassing browser auto-wrap that produced ghost empty lines on render)
// and dispatches 'input', so the counter listener handles updates.
listenChat('paste', (e) => {
    if (e.target.id !== 'message-input') return;
    const el = e.target;
    const pastedText = (e.clipboardData || window.clipboardData).getData('text');
    if (el.isContentEditable) {
        e.preventDefault();
        const currentLength = (el.textContent || '').length;
        const sel = window.getSelection();
        const selectedLength = sel?.toString().length ?? 0;
        const wouldOverflow = currentLength - selectedLength + pastedText.length > MSG_MAX();
        insertPlainTextAtCaret(el, pastedText, MSG_MAX());
        if (wouldOverflow) showToast(_('Message trimmed to {max} characters').replace('{max}', MSG_MAX()));
    } else {
        const val = el.value;
        const start = el.selectionStart;
        const end = el.selectionEnd;
        const newVal = val.slice(0, start) + pastedText + val.slice(end);
        if (newVal.length > MSG_MAX()) {
            e.preventDefault();
            const truncated = newVal.slice(0, MSG_MAX());
            el.value = truncated;
            el.selectionStart = el.selectionEnd = Math.min(start + pastedText.length, MSG_MAX());
            autoResizeTextarea(el);
            updateCounter(truncated);
            showToast(_('Message trimmed to {max} characters').replace('{max}', MSG_MAX()));
        }
    }
});

// ── Kategorie i archiwa — logika pomocnicza (bez bindingów) ─────────────────

// Tree sidebar — nav-cat-btn collapse/expand
// Default state is derived from unread rooms: the first category with an
// .tw-room-link.tw-room-link--not-seen is expanded; others are collapsed.
// Explicit user preference (expanded/collapsed in localStorage) takes precedence.
function categoryHasUnreadRoom(content) {
    return !!content.querySelector('.tw-room-link.tw-room-link--not-seen');
}

function closeOtherCategories(content, persist = false) {
    document.querySelectorAll('.tw-chat-cat-content').forEach(otherContent => {
        if (otherContent === content) return;
        otherContent.classList.remove('tw-open');
        const otherBtn = document.querySelector(`[data-cat-content="${otherContent.id}"]`);
        otherBtn?.setAttribute('aria-expanded', 'false');
        if (persist && otherContent.id) {
            localStorage.setItem(`chat-cat-${otherContent.id}`, 'collapsed');
        }
    });
}

function applyInitialCategoryState(btn, content) {
    const contentId = btn.dataset.catContent;
    if (!contentId || !content) return;

    const savedState = localStorage.getItem(`chat-cat-${contentId}`);
    let isOpen;
    if (savedState === 'expanded') {
        isOpen = true;
    } else if (savedState === 'collapsed') {
        isOpen = false;
    } else {
        isOpen = categoryHasUnreadRoom(content);
    }

    if (isOpen) closeOtherCategories(content);
    content.classList.toggle('tw-open', isOpen);
    btn.setAttribute('aria-expanded', String(isOpen));

    // When no explicit preference exists and the category is open because of
    // unread rooms, also reveal archive sections that contain unread rooms.
    if (!savedState && isOpen) {
        content.querySelectorAll('.tw-archive-section').forEach(archive => {
            if (archive.querySelector('.tw-room-link.tw-room-link--not-seen')) {
                archive.classList.add('tw-visible');
            }
        });
    }
}

const archiveSectionIds = ['pub-rooms-archive', 'tasks-archive', 'votes-archive', 'documents-archive', 'surveys-archive', 'federated-archive', 'prv-archive'];
const activeSectionIds = ['pub-rooms-active', 'tasks-active', 'votes-active', 'documents-active', 'surveys-active', 'federated-active', 'prv-active'];

function expandCategoriesWithArchivedRooms() {
    document.querySelectorAll('.tw-chat-cat-content').forEach(content => {
        if (!content.querySelector('.tw-archive-section .tw-room-link')) return;
        content.classList.add('tw-open');
        const catBtn = document.querySelector(`[data-cat-content="${content.id}"]`);
        catBtn?.setAttribute('aria-expanded', 'true');
    });
}

function setArchivesVisible(visible) {
    archiveSectionIds.forEach(targetId => {
        document.getElementById(`content-${targetId}`)?.classList.toggle('tw-visible', visible);
    });
    activeSectionIds.forEach(targetId => {
        document.getElementById(`content-${targetId}`)?.classList.toggle('tw-d-none', visible);
    });
    if (visible) expandCategoriesWithArchivedRooms();
    document.getElementById('room-list')?.classList.toggle('tw-archive-mode', visible);
    document.dispatchEvent(new CustomEvent('chat-archive-visibility-changed', { detail: { visible } }));
    document.getElementById('archive-toggle-global-btn')?.classList.toggle('tw-active', visible);
    if (visible) localStorage.setItem('chat-archive-global', 'visible');
    else localStorage.removeItem('chat-archive-global');
}

function toggleCategory(btn, content) {
    const isOpen = content.classList.contains('tw-open');
    if (!isOpen && !document.getElementById('archive-toggle-global-btn')?.classList.contains('tw-active')) {
        closeOtherCategories(content, true);
    }
    content.classList.toggle('tw-open', !isOpen);
    btn.setAttribute('aria-expanded', String(!isOpen));
    const contentId = btn.dataset.catContent;
    if (contentId) {
        localStorage.setItem(`chat-cat-${contentId}`, isOpen ? 'collapsed' : 'expanded');
    }
}

// ── Listenerzy delegowani (wiązani per mount) ───────────────────────────────

// Globalny toggle archiwów — delegowany, przycisk żyje w sidebarze podmienianym
// przy swapach, więc binding elementowy byłby martwy po pierwszej nawigacji.
listenChat('click', (e) => {
    const btn = e.target.closest('#archive-toggle-global-btn');
    if (!btn) return;
    setArchivesVisible(!btn.classList.contains('tw-active'));
});

// Wyszukiwarka pokoi — delegowana przez zdarzenie input.
listenChat('input', (e) => {
    if (e.target.id !== 'room-search') return;
    const query = e.target.value.trim().toLowerCase();
    document.querySelectorAll('.tw-room-link[data-room-id]').forEach(roomLink => {
        const name = (roomLink.querySelector('.tw-room-name')?.textContent || '').toLowerCase();
        roomLink.classList.toggle('tw-room-link--search-filtered-out', query !== '' && !name.includes(query));
    });
    updateSearchEmptyState(query);
});

// ── New-room modal ──────────────────────────────────────────────────────────
// Stan wyszukiwania jest modułowy: timer/abort dotyczą zawsze bieżącego modala,
// a elementy rozwiązujemy przy evencie (modal jest odtwarzany przy każdym mount).
let addRoomSearchTimer;
let addRoomSearchController;

function renderAddRoomResults(rooms) {
    const addRoomResults = document.getElementById('add-room-results');
    if (!addRoomResults) return;
    addRoomResults.replaceChildren();
    if (!rooms.length) return;

    const heading = document.createElement('p');
    heading.className = 'tw-text-muted tw-mb-2';
    heading.textContent = _('Existing rooms matching this name:');
    addRoomResults.appendChild(heading);

    const list = document.createElement('div');
    list.className = 'tw-list-group';
    rooms.forEach(room => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'tw-list-group-item tw-flex tw-items-center tw-justify-between tw-gap-2 tw-text-start';
        item.dataset.roomId = room.id;

        const name = document.createElement('span');
        name.className = 'tw-flex-1';
        name.textContent = room.title;
        item.appendChild(name);

        if (room.archived) {
            const badge = document.createElement('span');
            badge.className = 'tw-badge tw-badge-secondary tw-flex-shrink-0';
            badge.textContent = _('Archived');
            item.appendChild(badge);
        }
        list.appendChild(item);
    });
    addRoomResults.appendChild(list);
}

// New-room modal: search all public rooms as the name is typed. The server
// intentionally includes archived rooms so old discussions can be reused.
listenChat('input', (e) => {
    if (e.target.id !== 'add-room-input') return;
    const addRoomInput = e.target;
    const query = addRoomInput.value.trim();
    clearTimeout(addRoomSearchTimer);
    addRoomSearchController?.abort();
    renderAddRoomResults([]);
    if (!query) return;

    addRoomSearchTimer = setTimeout(async () => {
        addRoomSearchController = new AbortController();
        try {
            const url = new URL(addRoomInput.dataset.searchUrl, window.location.origin);
            url.searchParams.set('q', query);
            const response = await window.apiFetch(url.pathname + url.search, {
                fetchOptions: { signal: addRoomSearchController.signal },
            });
            if (response.ok) renderAddRoomResults((await response.json()).rooms || []);
        } catch (error) {
            if (error.name !== 'AbortError') renderAddRoomResults([]);
        }
    }, 200);
});

listenChat('click', (event) => {
    const results = event.target.closest('#add-room-results');
    if (!results) return;
    const room = event.target.closest('[data-room-id]');
    if (!room) return;
    if (typeof TwModal !== 'undefined') TwModal.hide(document.getElementById('add-room-modal'));
    navigateToRoom(room.dataset.roomId);
});

listenChat('submit', async (event) => {
    if (event.target.id !== 'add-room-form') return;
    event.preventDefault();
    const addRoomForm = event.target;
    const addRoomInput = document.getElementById('add-room-input');
    const addRoomError = document.getElementById('add-room-error');
    const title = addRoomInput?.value.trim() || '';
    if (!title) return;
    addRoomError?.classList.add('tw-d-none');
    try {
        const response = await window.apiFetch(addRoomForm.action, {
            method: 'POST',
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            body: new URLSearchParams({ title }),
        });
        const data = await response.json();
        if (!response.ok) {
            if (addRoomError) {
                addRoomError.textContent = data.error || _('Could not create the room.');
                addRoomError.classList.remove('tw-d-none');
            }
            return;
        }
        if (typeof TwModal !== 'undefined') TwModal.hide(document.getElementById('add-room-modal'));
        navigateToRoom(data.room_id);
    } catch {
        if (addRoomError) {
            addRoomError.textContent = _('Connection error.');
            addRoomError.classList.remove('tw-d-none');
        }
    }
});

// Modal events bąblują (tw-modal.js) — delegacja na document.
listenChat('shown.tw.modal', (e) => {
    if (e.target.id !== 'add-room-modal') return;
    document.getElementById('add-room-input')?.focus();
});
listenChat('hidden.tw.modal', (e) => {
    if (e.target.id !== 'add-room-modal') return;
    const addRoomInput = document.getElementById('add-room-input');
    if (addRoomInput) addRoomInput.value = '';
    document.getElementById('add-room-error')?.classList.add('tw-d-none');
    renderAddRoomResults([]);
});

// nav-cat-btn click: toggle category open/closed
listenChat('click', (e) => {
    const btn = e.target.closest('.tw-chat-cat-btn');
    if (!btn) return;
    const contentId = btn.dataset.catContent;
    const content = contentId ? document.getElementById(contentId) : null;
    if (!content) return;
    toggleCategory(btn, content);
});

listenChat("click", (e) => {
    if (e.target.closest(".tw-send-message")) {
        onSubmitMessage(DOM_API.getEnteredText(), DOM_API.getEditedMessageId());
    }
});

listenChat("keydown", (e) => {
    if (e.target.id !== "message-input") return;
    const el = e.target;
    const mod = e.ctrlKey || e.metaKey;

    // Rich text shortcuts
    if (el.isContentEditable) {
        if (mod && e.key === 'b') { e.preventDefault(); document.execCommand('bold'); updateToolbarState(); return; }
        if (mod && e.key === 'i') { e.preventDefault(); document.execCommand('italic'); updateToolbarState(); return; }
        if (mod && e.key === 'u') { e.preventDefault(); document.execCommand('underline'); updateToolbarState(); return; }
        // Enter sends on desktop; on mobile it inserts a new line.
        if (handleEnterKey(
            e,
            () => onSubmitMessage(DOM_API.getEnteredText(), DOM_API.getEditedMessageId()),
            mobileMedia.matches
        )) return;
        return;
    }

    if (e.key === 'Enter' && !mobileMedia.matches && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
        e.preventDefault();
        onSubmitMessage(DOM_API.getEnteredText(), DOM_API.getEditedMessageId());
    }
    if (e.key === "ArrowUp") {
        e.preventDefault();
        const message = DOM_API.getLatestOwnMessage();
        if (!DOM_API.isEditing()) {
            DOM_API.setEditing(message?.dataset.messageId);
        }
    }
});

listenChat('click', createImageClickHandler());

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-notif-switch');
    if (btn) {
        const newState = !(btn.dataset.enabled === "true" || btn.dataset.enabled === true);
        btn.dataset.enabled = newState;
        const icon = $("i", btn);
        icon?.classList.toggle('fa-bell', newState);
        icon?.classList.toggle('fa-bell-slash', !newState);
        const label = btn.querySelector('.tw-notif-label');
        if (label) label.textContent = newState ? _('Mute room') : _('Unmute room');
        const meta = btn.closest('.tw-room-link')?.querySelector('.tw-room-link-meta');
        if (meta) {
            meta.dataset.muted = newState ? 'false' : 'true';
            let mutedIcon = meta.querySelector('.tw-room-link-muted-icon');
            if (!newState) {
                if (!mutedIcon) {
                    mutedIcon = document.createElement('i');
                    mutedIcon.className = 'fas fa-bell-slash tw-room-link-muted-icon';
                    mutedIcon.title = _('Muted');
                    meta.appendChild(mutedIcon);
                }
            } else {
                mutedIcon?.remove();
            }
        }
        onToggleNotifications(btn.dataset.roomId, newState);
    }
});

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-seen-switch');
    if (btn) {
        e.preventDefault();
        e.stopPropagation();
        const isCurrentlySeen = btn.dataset.seen === "true";
        const newState = !isCurrentlySeen;
        DOM_API.getRoomLinkDiv(btn.dataset.roomId)?.classList.toggle('tw-room-link--not-seen', !newState);
        DOM_API.setRoomSeenIconState(btn.dataset.roomId, newState);
        onToggleSeen(btn.dataset.roomId, newState);
        // Update unread filter if it's active
        if (typeof window.updateUnreadFilter === 'function') {
            window.updateUnreadFilter();
        }
    }
});

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-anonymous-toggle');
    if (btn) {
        btn.classList.toggle('tw-active');
    }
});

listenChat('keydown', (e) => {
    if (e.key === "Escape" && DOM_API.isEditing()) {
        DOM_API.stopEditing();
    }
});

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-delete-images-preview');
    if (btn) DOM_API.clearFiles(btn.dataset.roomId);
});

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-copy-room-url');
    if (btn) {
        e.preventDefault();
        e.stopPropagation();
        copyRoomLink(btn.dataset.roomId, btn);
    }
});

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-copy-message-url');
    if (btn) {
        e.preventDefault();
        e.stopPropagation();
        copyMessageLink(btn.dataset.roomId, btn.dataset.messageId, btn);
    }
});

listenChat("change", (e) => {
    if (!e.target.classList.contains("tw-file-input")) return;
    const files = e.target.files;
    const preview_container = DOM_API.getPreviewDiv();
    preview_container?.querySelectorAll('.tw-new-attachment').forEach(image => {
        image.closest('.tw-image-preview-wrapper')?.remove();
    });
    if (files.length > 0) DOM_API.getPreviewContainer().classList.remove('tw-d-none');
    for (let i = 0; i < files.length; ++i) {
        const file = files.item(i);
        const fr = new FileReader();
        const preview_id = `preview-new-${i}-${Date.now()}`;
        preview_container?.insertAdjacentHTML('beforeend', `<div class="tw-image-preview-wrapper">
            <img class='tw-image-preview tw-new-attachment' id='${preview_id}'>
            <button class="tw-btn tw-btn-sm tw-btn-danger tw-remove-new-attachment tw-image-preview-remove"
                data-preview-id="${preview_id}" data-file-index="${i}" type="button">×</button>
        </div>`);
        fr.onload = (e) => {
            document.getElementById(preview_id).src = e.target.result;
        };
        fr.readAsDataURL(file);
    }
});

// ── Shared handlers from chat-core.js ────────────────────────────────────

listenChat('click', createVoteHandler(function(eventName, messageId, isAdd) {
    const btn = document.querySelector('.tw-msg-vote[data-event-name="' + eventName + '"][data-message-id="' + messageId + '"]');
    if (btn) btn.classList.toggle('tw-active', isAdd);
    onUpdateVote.call(btn, eventName, messageId, isAdd);
}));

listenChat('click', createReactionHandler(function(reaction, messageId) {
    onToggleReaction(reaction, messageId);
}));

listenChat('click', createBookmarkHandler(toggleMessageBookmark));

listenChat('click', createHistoryHandler(function(messageId) {
    onMessageHistory(messageId);
}));

listenChat('click', createEditHandler(function(messageId, inputEl) {
    DOM_API.setEditing(messageId);
}, null));

listenChat("click", (e) => {
    const btn = e.target.closest(".tw-remove-existing-attachment");
    if (btn) {
        e.preventDefault();
        e.stopPropagation();
        DOM_API.addRemovedAttachment(btn.dataset.filename);
        btn.closest('.tw-image-preview-wrapper')?.remove();
        if (DOM_API.getPreviewDiv()?.children.length === 0) {
            DOM_API.getPreviewContainer().classList.add('tw-d-none');
        }
    }
});

listenChat("click", (e) => {
    const btn = e.target.closest(".tw-remove-new-attachment");
    if (btn) {
        e.preventDefault();
        e.stopPropagation();
        const fileInput = DOM_API.getFileInput();
        const removedIndex = Number(btn.dataset.fileIndex);
        if (fileInput?.files && Number.isInteger(removedIndex)) {
            const remainingFiles = Array.from(fileInput.files).filter((_, index) => index !== removedIndex);
            const transfer = new DataTransfer();
            remainingFiles.forEach(file => transfer.items.add(file));
            fileInput.files = transfer.files;
        }
        btn.closest('.tw-image-preview-wrapper')?.remove();
        const previewDiv = DOM_API.getPreviewDiv();
        previewDiv?.querySelectorAll('.tw-new-attachment').forEach((image, index) => {
            const removeButton = image.closest('.tw-image-preview-wrapper')?.querySelector('.tw-remove-new-attachment');
            if (removeButton) removeButton.dataset.fileIndex = index;
        });
        if (previewDiv && $$('.tw-new-attachment', previewDiv).length === 0) {
            if (fileInput) fileInput.value = "";
        }
        if (previewDiv?.children.length === 0) {
            DOM_API.getPreviewContainer().classList.add('tw-d-none');
        }
    }
});

// Quote/Reply — preview i input rozwiązujemy przy evencie: treść pokoju jest
// odtwarzana przy każdym joinie, więc elementy przechwycone w domknięciu byłyby
// martwe już po pierwszym joinie, nie dopiero po swapie.
listenChat('click', createReplyHandler(
    function(msgId, username, snippet) {
        setReplyTarget(msgId, username, snippet);
        document.getElementById('message-input')?.focus();
    },
    null,
    null,
    null
));

listenChat('click', createQuoteJumpHandler(
    () => document.querySelector('#room .tw-chat-messages')
));

listenChat('click', (e) => {
    if (e.target.closest('#reply-preview-close')) {
        clearReplyTarget(document.getElementById('reply-preview'));
        return;
    }
});

listenChat('click', handleRoomLinkClick);

function handleRoomLinkClick(e) {
    if (e.target.closest('.tw-room-link-actions')) return;
    const roomLink = e.target.closest('.tw-room-link');
    if (!roomLink) return;
    cancelInitialRoomPreview();
    if (roomLink.classList.contains("tw-room-link--joined")) {
        // Mobile: klik w już aktywny pokój = wróć do niego (lista nakłada się
        // na pokój). Nawigacja przez URL — router sam zauważy identyczną trasę.
        if (mobileMedia.matches) navigateToRoom(parseInt(roomLink.dataset.roomId));
        return;
    }
    const room_id = roomLink.getAttribute("data-room-id");
    roomLink.classList.add('tw-room-link--tapping');
    setTimeout(() => roomLink.classList.remove('tw-room-link--tapping'), 300);
    DOM_API.getRoomLinkDiv(room_id)?.classList.remove("tw-room-link--not-seen");
    DOM_API.setRoomSeenIconState(room_id, true);
    navigateToRoom(parseInt(room_id));
    if (typeof window.updateUnreadFilter === 'function') {
        window.updateUnreadFilter();
    }
}

// ── Swipe pokoju (mobile) — delegowane, elementy przy evencie ───────────────

listenChat('touchstart', (e) => {
    if (e.target.closest('.tw-room-list-col')) cancelInitialRoomPreview();
}, { passive: true });

// Chat-only swipe: right-to-left opens the room list. Keep the Android
// system back-gesture area free by ignoring touches that start at the edge.
(function initRoomListSwipe() {
    const MIN_DX = 60;
    const LEFT_EDGE_GUARD_RATIO = 0.25;
    const RIGHT_EDGE_GUARD = 32;
    let startX = 0;
    let startY = 0;
    let tracking = false;
    let canOpenRoomList = false;
    let suppressClickUntil = 0;

    listenChat('touchstart', (e) => {
        if (!mobileMedia.matches || e.touches.length !== 1) return;
        if (!e.target.closest('.tw-chat-root-messages')) return;
        if (e.target.closest('input, textarea, select, [contenteditable]')) return;
        const chatRoomsEl = document.querySelector('.tw-chat-rooms');
        if (!chatRoomsEl) return;

        const touch = e.touches[0];
        tracking = true;
        canOpenRoomList = !document.getElementById('sidebar')?.classList.contains('tw-sidebar-open')
            && !chatRoomsEl.classList.contains('tw-room-list-showing')
            && touch.clientX > window.innerWidth * LEFT_EDGE_GUARD_RATIO
            && touch.clientX < window.innerWidth - RIGHT_EDGE_GUARD;
        startX = touch.clientX;
        startY = touch.clientY;
    }, { passive: true });

    const stopTracking = () => {
        tracking = false;
    };

    listenChat('touchcancel', stopTracking, { passive: true });
    listenChat('touchend', (e) => {
        if (!tracking) return;
        tracking = false;
        const touch = e.changedTouches[0];
        if (!touch) return;

        const dx = touch.clientX - startX;
        const dy = touch.clientY - startY;
        if (Math.abs(dy) > Math.abs(dx)) return;
        if (Math.abs(dx) >= MIN_DX) suppressClickUntil = Date.now() + 500;
        if (canOpenRoomList && dx <= -MIN_DX) navigateToRoomList();
    }, { passive: true });

    listenChat('click', (e) => {
        if (Date.now() >= suppressClickUntil) return;
        e.preventDefault();
        e.stopPropagation();
        suppressClickUntil = 0;
    }, true);
})();

// ── Breadcrumb — delegowane click/keydown; obserwator aria per mount ─────────

function closestBreadcrumb(target) {
    // Clicking directly on text inside a segment gives a TEXT_NODE target,
    // which has no .closest(); use its parent element instead.
    const el = target.nodeType === Node.TEXT_NODE ? target.parentElement : target;
    return el?.closest('#chat-breadcrumb') || null;
}

// #chat-breadcrumb: on mobile acts as a back button to the room list.
listenChat('click', (e) => {
    if (e.button !== 0) return;
    const bc = closestBreadcrumb(e.target);
    if (!bc) return;
    if (mobileMedia.matches) navigateToRoomList();
});

// Tap-to-close: przy rozwiniętej liście (szuflada 80% od prawej) klik
// w odsłonięty pasek pokoju po lewej zamyka listę. Capture — przechwytuje
// klik zanim zadziałają linki/przyciski/podgląd obrazków pod spodem.
listenChat('click', (e) => {
    if (e.button !== 0) return;
    if (!mobileMedia.matches) return;
    if (!document.querySelector('.tw-chat-rooms')?.classList.contains('tw-room-list-showing')) return;
    if (!e.target.closest('.tw-chat-root-messages')) return;
    e.preventDefault();
    e.stopPropagation();
    const roomId = getCurrentRoomId();
    if (roomId != null) navigateToRoom(roomId);
}, true);

listenChat('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const bc = closestBreadcrumb(e.target);
    if (!bc) return;
    e.preventDefault();
    if (mobileMedia.matches) navigateToRoomList();
});

// ── Rename room — delegowane; elementy modala przy evencie ───────────────────

let renameRoomId = null;
let renameOriginalTitle = null;

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-rename-room-btn');
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    renameRoomId = btn.dataset.roomId;
    renameOriginalTitle = btn.dataset.roomTitle || '';
    const renameModal = document.getElementById('rename-room-modal');
    const renameInput = document.getElementById('rename-room-input');
    const renameError = document.getElementById('rename-room-error');
    if (renameInput) renameInput.value = renameOriginalTitle;
    if (renameError) { renameError.classList.add('tw-d-none'); renameError.textContent = ''; }
    if (renameModal && typeof TwModal !== 'undefined') TwModal.show(renameModal);
    setTimeout(() => document.getElementById('rename-room-input')?.select(), 300);
});

listenChat('click', async (e) => {
    if (!e.target.closest('#rename-room-confirm')) return;
    if (!renameRoomId) return;
    const renameModal = document.getElementById('rename-room-modal');
    const renameInput = document.getElementById('rename-room-input');
    const renameError = document.getElementById('rename-room-error');
    const showRenameError = (msg) => { if (renameError) { renameError.textContent = msg; renameError.classList.remove('tw-d-none'); } };
    const newTitle = (renameInput?.value || '').trim();
    if (!newTitle) { showRenameError(_('The name cannot be empty.')); return; }
    if (newTitle === renameOriginalTitle) {
        if (renameModal && typeof TwModal !== 'undefined') TwModal.hide(renameModal);
        return;
    }
    try {
        const resp = await window.apiFetch(`/chat/api/room/${renameRoomId}/rename/`, {
            method: 'POST',
            body: { title: newTitle },
        });
        const data = await resp.json();
        if (!resp.ok) { showRenameError(data.error || _('Error.')); return; }
        if (renameModal && typeof TwModal !== 'undefined') TwModal.hide(renameModal);
        const roomLink = document.querySelector(`.tw-room-link[data-room-id="${renameRoomId}"]`);
        if (roomLink) {
            roomLink.querySelector('.tw-room-name')?.replaceChildren(document.createTextNode(data.title));
            const btn = roomLink.querySelector('.tw-rename-room-btn');
            if (btn) btn.dataset.roomTitle = data.title;
        }
        showToast(_('Room name changed.'));
    } catch {
        showRenameError(_('Connection error.'));
    }
});

listenChat('keydown', (e) => {
    if (e.target.id !== 'rename-room-input') return;
    if (e.key === 'Enter') document.getElementById('rename-room-confirm')?.click();
});

// ── Read by dropdown toggle ─────────────────────────────────────────────────
let openReadByDropdown = null;

listenChat('click', (e) => {
    const btn = e.target.closest('.tw-read-by-toggle');
    if (btn) {
        e.preventDefault();
        e.stopPropagation();
        const messageId = btn.dataset.messageId;
        const dropdown = document.getElementById(`read-by-dropdown-${messageId}`);
        if (!dropdown) return;

        // Close previously open dropdown
        if (openReadByDropdown && openReadByDropdown !== dropdown) {
            openReadByDropdown.classList.add('tw-d-none');
        }

        // Toggle current dropdown
        const isHidden = dropdown.classList.contains('tw-d-none');
        dropdown.classList.toggle('tw-d-none', !isHidden);
        openReadByDropdown = isHidden ? dropdown : null;
    } else if (openReadByDropdown && !e.target.closest('.tw-read-by-dropdown')) {
        // Close dropdown when clicking outside
        openReadByDropdown.classList.add('tw-d-none');
        openReadByDropdown = null;
    }
});

// ── Per-mount: inicjalizacja zależna od serwerowego DOM ─────────────────────
// Uruchamiana przy każdym mount strony czatu (pierwszy load i każdy swap),
// bo serwer renderuje sidebar od zera. teardown zdejmuje obserwator breadcrumb.
let breadcrumbObserver = null;
let breadcrumbFlashTimer = null;
let previousListShowing = false;

function flashBreadcrumbOnListHide() {
    if (!mobileMedia.matches) return;
    const bc = document.getElementById('chat-breadcrumb');
    if (!bc) return;
    bc.classList.remove('tw-chat-breadcrumb--flash');
    void bc.offsetWidth;
    bc.classList.add('tw-chat-breadcrumb--flash');
    if (breadcrumbFlashTimer !== null) clearTimeout(breadcrumbFlashTimer);
    breadcrumbFlashTimer = setTimeout(() => {
        bc.classList.remove('tw-chat-breadcrumb--flash');
        breadcrumbFlashTimer = null;
    }, 1400);
}

function updateBreadcrumbAria() {
    const chatRoomsEl = document.querySelector('.tw-chat-rooms');
    const listShowing = chatRoomsEl?.classList.contains('tw-room-list-showing') || false;
    const bc = document.getElementById('chat-breadcrumb');
    if (bc) {
        bc.setAttribute('aria-expanded', String(listShowing));
        if (previousListShowing && !listShowing) flashBreadcrumbOnListHide();
    }
    previousListShowing = listShowing;
}

function initChatPageUi() {
    attachChatPageListeners();
    toolbarHandle = initFormattingToolbar(document, () => $('#message-input'));

    document.querySelectorAll('.tw-chat-cat-btn').forEach(btn => {
        const contentId = btn.dataset.catContent;
        const content = contentId ? document.getElementById(contentId) : null;
        if (!content) return;
        applyInitialCategoryState(btn, content);
    });

    if (localStorage.getItem('chat-archive-global') === 'visible') {
        setArchivesVisible(true);
    }

    // Desktop room-list collapse is no longer supported — always show the list.
    // Clean up any stale state from previous sessions.
    document.querySelector('.tw-chat-rooms')?.classList.remove('tw-room-list-hidden');
    localStorage.removeItem('chat-desktop-room-list-hidden');
    localStorage.removeItem('chat-room-list-hidden');

    previousListShowing = false;
    const chatRoomsEl = document.querySelector('.tw-chat-rooms');
    if (chatRoomsEl) {
        breadcrumbObserver = new MutationObserver(updateBreadcrumbAria);
        breadcrumbObserver.observe(chatRoomsEl, {
            attributes: true,
            attributeFilter: ['class'],
        });
    }
    updateBreadcrumbAria();
}

function teardownChatPageUi() {
    detachChatPageListeners();
    toolbarHandle?.dispose();
    toolbarHandle = null;
    breadcrumbObserver?.disconnect();
    breadcrumbObserver = null;
    if (breadcrumbFlashTimer !== null) {
        clearTimeout(breadcrumbFlashTimer);
        breadcrumbFlashTimer = null;
    }
    previousListShowing = false;
    openReadByDropdown = null;
}

let chatUiMounted = false;

function syncChatUiMountState() {
    const present = Boolean(document.querySelector('.tw-chat-rooms'));
    if (present && !chatUiMounted) {
        chatUiMounted = true;
        initChatPageUi();
    } else if (!present && chatUiMounted) {
        chatUiMounted = false;
        teardownChatPageUi();
    }
}

// Niezależny obserwator jak w chat.js / chat-embedded.js — przeżywa swapy,
// bo rejestruje się przy evaluacji modułu, a moduł nie re-ewaluuje się.
if (document.body) {
    new MutationObserver(syncChatUiMountState).observe(document.body, { childList: true, subtree: true });
}
window.wkOnReady(syncChatUiMountState);
