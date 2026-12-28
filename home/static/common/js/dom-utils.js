/**
 * @file dom-utils.js
 * Shared DOM/network helpers and declarative `data-tw-*` click/submit actions.
 * Loaded before app.js and ES modules — classic script, exposes window.* API.
 *
 * Attributes:
 *   data-tw-back                      - history.back(); combined with
 *     data-tw-back-skip-referrer="/edit/" it goes history.go(-2) when the
 *     referrer contains the given fragment
 *   data-tw-remove="selector"         - removes closest matching ancestor
 *   data-tw-native-confirm="message" - asks window.confirm before activation
 *   data-tw-submit-once               - disables the button and submits its form
 *   data-tw-autosubmit                - submits the control's form on change and
 *     disables the control while the request is in flight (checkboxes, selects)
 *   data-vote-submit (on a form)      - guards against double submission and,
 *     when the submitter carries data-vote-confirm-message/action, asks first
 *     in a shared TwModal.confirm; optional extras: data-vote-confirm-title /
 *     data-vote-confirm-cancel / data-vote-confirm-item-label on the form,
 *     data-vote-confirm-item-title / data-vote-confirm-irreversible on the submitter
 */
(function () {
    'use strict';

    window.wkOnReady = function wkOnReady(callback) {
        if (typeof callback !== 'function') return;
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', function () { callback(); }, {once: true});
        } else {
            callback();
        }
    };

    /**
     * Runs `callback` for the initial page and after every boosted body swap.
     * Callbacks must be idempotent: a module first evaluated inside swapped
     * content can run immediately and then once more when wk:page-content-loaded
     * fires for that same swap.
     */
    window.wkOnPageContent = function wkOnPageContent(callback) {
        if (typeof callback !== 'function') return;
        window.wkOnReady(callback);
        document.addEventListener('wk:page-content-loaded', function () { callback(); });
    };

    /** Escapes HTML special characters for safe interpolation into markup. */
    window.escapeHtml = function escapeHtml(unsafe) {
        return String(unsafe == null ? '' : unsafe)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    };

    /** Reads the Django CSRF token from the `csrftoken` cookie. */
    window.getCSRFToken = function getCSRFToken() {
        const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/);
        return match ? decodeURIComponent(match[1]) : '';
    };

    /**
     * fetch() with CSRF header and same-origin credentials.
     * `body`: plain object → JSON; FormData/URLSearchParams/string → sent as-is.
     */
    window.apiFetch = function apiFetch(url, options) {
        const opts = options || {};
        const body = opts.body;
        const headers = Object.assign({'X-CSRFToken': window.getCSRFToken()}, opts.headers);
        const fetchOpts = Object.assign({
            method: 'GET',
            credentials: 'same-origin',
            headers: headers,
        }, opts.fetchOptions);

        if (opts.method) {
            fetchOpts.method = opts.method;
        }
        if (body !== undefined && body !== null) {
            if (body instanceof FormData || body instanceof URLSearchParams || typeof body === 'string') {
                fetchOpts.body = body;
            } else {
                headers['Content-Type'] = 'application/json';
                fetchOpts.body = JSON.stringify(body);
            }
        }
        return fetch(url, fetchOpts);
    };

    /**
     * Reads a `{% json_script %}` / `<script type="application/json">` payload.
     * Returns `fallback` (default null) when the element is missing or invalid.
     */
    window.readJsonScript = function readJsonScript(id, fallback) {
        const el = document.getElementById(id);
        if (!el) return fallback === undefined ? null : fallback;
        try {
            return JSON.parse(el.textContent);
        } catch (err) {
            return fallback === undefined ? null : fallback;
        }
    };

    /**
     * Positions `floating` next to `target` for the given placement
     * ('top'|'bottom'|'left'|'right'), clamped to the viewport.
     * Shared by tw-tooltip.js and tw-popover.js — called at show time, so the
     * load order of the component scripts does not matter.
     */
    window.positionFloating = function positionFloating(target, floating, placement, margin) {
        margin = margin || 8;
        const rect = target.getBoundingClientRect();
        const fRect = floating.getBoundingClientRect();
        const scrollX = window.scrollX || window.pageXOffset;
        const scrollY = window.scrollY || window.pageYOffset;
        let top = 0;
        let left = 0;

        if (placement === 'top') {
            top = rect.top + scrollY - fRect.height - margin;
            left = rect.left + scrollX + (rect.width - fRect.width) / 2;
        } else if (placement === 'bottom') {
            top = rect.bottom + scrollY + margin;
            left = rect.left + scrollX + (rect.width - fRect.width) / 2;
        } else if (placement === 'left') {
            top = rect.top + scrollY + (rect.height - fRect.height) / 2;
            left = rect.left + scrollX - fRect.width - margin;
        } else if (placement === 'right') {
            top = rect.top + scrollY + (rect.height - fRect.height) / 2;
            left = rect.right + scrollX + margin;
        }

        const pad = 4;
        if (left < pad) left = pad;
        if (left + fRect.width > window.innerWidth - pad) {
            left = window.innerWidth - fRect.width - pad;
        }
        if (top < scrollY + pad) top = scrollY + pad;
        if (top + fRect.height > scrollY + window.innerHeight - pad) {
            top = scrollY + window.innerHeight - fRect.height - pad;
        }

        floating.style.top = top + 'px';
        floating.style.left = left + 'px';
        floating.dataset.twPlacement = placement;
    };

    /** Classic debounce: delays fn until `ms` after the last call. */
    window.debounce = function debounce(fn, ms) {
        let timer = null;
        return function debounced() {
            const args = arguments;
            const self = this;
            clearTimeout(timer);
            timer = setTimeout(function () { fn.apply(self, args); }, ms);
        };
    };

    // ── Delegated data-tw-* actions ─────────────────────────────────────────
    document.addEventListener('click', function (e) {
        if (e.button !== 0) return;
        const copyLinkEl = e.target.closest && e.target.closest('[data-tw-copy-link]');
        if (copyLinkEl) {
            e.preventDefault();
            const url = new URL(copyLinkEl.dataset.copyUrl, window.location.origin).href;
            const copy = async () => {
                try {
                    if (navigator.clipboard?.writeText) {
                        await navigator.clipboard.writeText(url);
                    } else {
                        throw new Error('Clipboard API unavailable');
                    }
                    return true;
                } catch (_) {
                    const textarea = document.createElement('textarea');
                    textarea.value = url;
                    textarea.className = 'tw-offscreen';
                    document.body.appendChild(textarea);
                    textarea.select();
                    let success = false;
                    try { success = document.execCommand('copy'); } catch (_) {}
                    textarea.remove();
                    return success;
                }
            };
            void copy().then((success) => {
                if (window.showToast) window.showToast(success ? copyLinkEl.dataset.copySuccess : copyLinkEl.dataset.copyFailure);
            });
            return;
        }
        const confirmEl = e.target.closest && e.target.closest('[data-tw-native-confirm]');
        if (confirmEl && !window.confirm(confirmEl.getAttribute('data-tw-native-confirm') || '')) {
            e.preventDefault();
            e.stopPropagation();
            return;
        }
        const backEl = e.target.closest && e.target.closest('[data-tw-back]');
        if (backEl) {
            e.preventDefault();
            const skip = backEl.getAttribute('data-tw-back-skip-referrer');
            if (skip && document.referrer.indexOf(skip) !== -1) window.history.go(-2);
            else window.history.back();
            return;
        }
        const removeEl = e.target.closest && e.target.closest('[data-tw-remove]');
        if (removeEl) {
            const target = removeEl.closest(removeEl.getAttribute('data-tw-remove'));
            if (target) target.remove();
            return;
        }
        const onceEl = e.target.closest && e.target.closest('[data-tw-submit-once]');
        if (onceEl) {
            e.preventDefault();
            const form = onceEl.form;
            if (!form) return;
            if (typeof form.requestSubmit === 'function') {
                let submitted = false;
                form.addEventListener('submit', () => { submitted = true; }, {once: true});
                form.requestSubmit(onceEl);
                if (submitted) onceEl.disabled = true;
            } else {
                onceEl.disabled = true;
                form.submit();
            }
        }
    });

    document.addEventListener('change', function (e) {
        const el = e.target.closest && e.target.closest('[data-tw-autosubmit]');
        if (!el || el.disabled || !el.form) return;
        el.disabled = true;
        if (typeof el.form.requestSubmit === 'function') el.form.requestSubmit();
        else el.form.submit();
    });

    document.addEventListener('submit', function (e) {
        const voteForm = e.target.matches && e.target.matches('[data-vote-submit]') ? e.target : null;
        if (!voteForm) return;
        if (voteForm.dataset.confirmed !== 'true') {
            const submitter = e.submitter;
            if (submitter && submitter.dataset.voteConfirmMessage && window.TwModal?.confirm) {
                e.preventDefault();
                window.TwModal.confirm({
                    title: voteForm.dataset.voteConfirmTitle,
                    message: submitter.dataset.voteConfirmMessage,
                    confirmLabel: submitter.dataset.voteConfirmAction,
                    cancelLabel: voteForm.dataset.voteConfirmCancel,
                    itemTitle: submitter.dataset.voteConfirmItemTitle,
                    itemTitleLabel: voteForm.dataset.voteConfirmItemLabel,
                    irreversible: submitter.dataset.voteConfirmIrreversible !== undefined,
                    irreversibleLabel: submitter.dataset.voteConfirmIrreversible || undefined,
                    onConfirm: function () {
                        voteForm.dataset.confirmed = 'true';
                        if (typeof voteForm.requestSubmit === 'function') voteForm.requestSubmit(submitter);
                        else submitter.click();
                    },
                });
                return;
            }
        } else {
            delete voteForm.dataset.confirmed;
        }
        if (voteForm.dataset.submitting === 'true') {
            e.preventDefault();
            return;
        }

        voteForm.dataset.submitting = 'true';
        voteForm.setAttribute('aria-busy', 'true');
        if (e.submitter?.name) {
            const selectedVote = document.createElement('input');
            selectedVote.type = 'hidden';
            selectedVote.name = e.submitter.name;
            selectedVote.value = e.submitter.value;
            selectedVote.dataset.voteSubmitValue = 'true';
            voteForm.appendChild(selectedVote);
        }
        voteForm.querySelectorAll('button[type="submit"]').forEach((button) => {
            button.disabled = true;
        });
        const status = voteForm.querySelector('[data-vote-submit-status]');
        if (status) status.classList.remove('tw-hidden');
    });

    window.addEventListener('pageshow', function () {
        document.querySelectorAll('[data-vote-submit]').forEach(function (voteForm) {
            voteForm.dataset.submitting = 'false';
            voteForm.removeAttribute('aria-busy');
            voteForm.querySelectorAll('button[type="submit"]').forEach(function (button) {
                button.disabled = false;
            });
            voteForm.querySelector('[data-vote-submit-value]')?.remove();
            const status = voteForm.querySelector('[data-vote-submit-status]');
            if (status) status.classList.add('tw-hidden');
        });
    });
})();
