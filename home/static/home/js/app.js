/**
 * Main application JavaScript
 * Consolidates inline scripts from various templates
 */

(function() {
    const pageAttributes = [
        'lang',
        'data-prefs-scope',
        'data-prefs-tab',
        'data-presence-green-minutes',
        'data-presence-yellow-days',
        'data-user-id',
        'data-theme-preference',
    ];
    let nextPageDocument = null;

    document.addEventListener('htmx:beforeSwap', function(event) {
        if (event.detail.target !== document.body || !event.detail.xhr?.responseText) return;
        nextPageDocument = new DOMParser().parseFromString(event.detail.xhr.responseText, 'text/html');
        if (
            !nextPageDocument.getElementById('global-citizens-audio-join') ||
            !nextPageDocument.getElementById('global-citizens-audio-mute')
        ) {
            event.detail.shouldSwap = false;
            window.location.assign(
                event.detail.xhr.responseURL || event.detail.pathInfo?.requestPath || window.location.href
            );
            nextPageDocument = null;
        }
    });

    document.addEventListener('htmx:afterSettle', function(event) {
        if (event.detail.target !== document.body) return;
        if (nextPageDocument) {
            const currentRoot = document.documentElement;
            const nextRoot = nextPageDocument.documentElement;
            pageAttributes.forEach(function(name) {
                if (nextRoot.hasAttribute(name)) currentRoot.setAttribute(name, nextRoot.getAttribute(name));
                else currentRoot.removeAttribute(name);
            });
            document.body.className = nextPageDocument.body.className;
            const boostNavigation = nextPageDocument.body.getAttribute('hx-boost');
            if (boostNavigation === null) document.body.removeAttribute('hx-boost');
            else document.body.setAttribute('hx-boost', boostNavigation);
            nextPageDocument = null;
        }

        window.initSearchFocusRestore?.(document);
        window.initShiftRangeCheckboxes?.(document);
        window.initSelectAllCheckboxes?.(document);
        window.initExclusiveInputs?.(document);
        window.initSidebarControls?.();
        window.initFileSizeValidation?.(document);
        window.initResponsiveControls?.(document);
        window.PagePrefs?.init();
        window.PagePrefs?.patchSidebarLinks();
        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
    });
})();

window.wkNavigate = function(url) {
    const target = new URL(url, window.location.href);
    if (target.origin !== window.location.origin || !window.htmx) {
        window.location.assign(target.href);
        return;
    }
    window.htmx.ajax('GET', target.href, {
        target: 'body',
        swap: 'innerHTML',
        push: target.href,
    });
};

(function() {
    window.initSearchFocusRestore = function(root) {
        (root || document).querySelectorAll('form[data-restore-search-focus]').forEach(function(form) {
            if (form.dataset.searchFocusRestoreInitialized === 'true') return;
            const input = form.querySelector('input[type="search"]');
            if (!input) return;

            form.dataset.searchFocusRestoreInitialized = 'true';
            const storageKey = 'wikikracja:search-focus:' + window.location.pathname + ':' + (form.dataset.restoreSearchFocusKey || input.id || input.name);

            try {
                const state = JSON.parse(window.sessionStorage.getItem(storageKey));
                window.sessionStorage.removeItem(storageKey);
                if (state && state.path === window.location.pathname && state.query === input.value.trim()) {
                    input.focus({ preventScroll: true });
                    if (typeof input.setSelectionRange === 'function') {
                        const start = Math.max(0, Math.min(state.selectionStart ?? input.value.length, input.value.length));
                        const end = Math.max(start, Math.min(state.selectionEnd ?? start, input.value.length));
                        input.setSelectionRange(start, end);
                    }
                }
            } catch (_) {
                // Storage may be unavailable in private browsing contexts.
            }

            form.addEventListener('submit', function() {
                if (document.activeElement !== input) return;
                try {
                    window.sessionStorage.setItem(storageKey, JSON.stringify({
                        path: window.location.pathname,
                        query: input.value.trim(),
                        selectionStart: input.selectionStart,
                        selectionEnd: input.selectionEnd,
                    }));
                } catch (_) {
                    // Storage may be unavailable in private browsing contexts.
                }
            });
        });
    };

    window.wkOnReady(function() {
        window.initSearchFocusRestore(document);
    });
})();

(function() {
    const lastCheckedByForm = new WeakMap();
    const shiftedLabels = new WeakSet();

    window.initShiftRangeCheckboxes = function(root) {
        (root || document).querySelectorAll('input[type="checkbox"][data-shift-range-select]').forEach(function(input) {
            if (input.dataset.shiftRangeInitialized === 'true') return;
            input.dataset.shiftRangeInitialized = 'true';
            Array.from(input.labels || []).forEach(function(label) {
                label.addEventListener('click', function(event) {
                    if (event.shiftKey) shiftedLabels.add(input);
                });
            });
            input.addEventListener('click', function(event) {
                const form = input.form;
                if (!form) return;
                const shiftRange = event.shiftKey || shiftedLabels.has(input);
                shiftedLabels.delete(input);

                let lastCheckedByName = lastCheckedByForm.get(form);
                if (!lastCheckedByName) {
                    lastCheckedByName = new Map();
                    lastCheckedByForm.set(form, lastCheckedByName);
                }

                const previous = lastCheckedByName.get(input.name);
                if (shiftRange && previous) {
                    const options = Array.from(form.querySelectorAll('input[type="checkbox"][data-shift-range-select]'))
                        .filter(function(option) { return option.name === input.name; });
                    const previousIndex = options.indexOf(previous);
                    const currentIndex = options.indexOf(input);
                    if (previousIndex !== -1 && currentIndex !== -1) {
                        const start = Math.min(previousIndex, currentIndex);
                        const end = Math.max(previousIndex, currentIndex);
                        for (let index = start; index <= end; index++) {
                            const option = options[index];
                            if (option.checked === input.checked) continue;
                            option.checked = input.checked;
                            option.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }
                }
                lastCheckedByName.set(input.name, input);
            });
        });
    };

    window.initSelectAllCheckboxes = function(root) {
        (root || document).querySelectorAll('button[data-select-all-checkboxes]').forEach(function(button) {
            if (button.dataset.selectAllCheckboxesInitialized === 'true') return;
            button.dataset.selectAllCheckboxesInitialized = 'true';
            const form = button.closest('form');
            if (!form) return;
            const name = button.dataset.selectAllCheckboxes;
            const options = Array.from(form.querySelectorAll('input[type="checkbox"][data-shift-range-select]'))
                .filter(function(input) { return input.name === name; });
            function updateLabel() {
                const allChecked = options.length > 0 && options.every(function(input) { return input.checked; });
                button.textContent = allChecked ? button.dataset.deselectAllLabel : button.dataset.selectAllLabel;
            }
            options.forEach(function(input) {
                input.addEventListener('change', updateLabel);
            });
            updateLabel();
            button.addEventListener('click', function() {
                const checkAll = !options.every(function(input) { return input.checked; });
                options.forEach(function(input) {
                    if (input.checked === checkAll) return;
                    input.checked = checkAll;
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                });
                updateLabel();
            });
        });
    };

    window.wkOnReady(function() {
        window.initShiftRangeCheckboxes(document);
        window.initSelectAllCheckboxes(document);
    });
})();

(function() {
    const cache = new Map();
    const waiting = new Map();
    let scheduled = false;

    function addAnchor(anchor) {
        if (!(anchor instanceof HTMLAnchorElement) || anchor.closest('[contenteditable="true"]')) return;
        const href = (anchor.getAttribute('href') || '').trim();
        const label = anchor.textContent.trim();
        if (!href || (label !== href && label !== anchor.href)) return;

        let url;
        try {
            url = new URL(anchor.href, window.location.href);
        } catch (_) {
            return;
        }
        if (!['http:', 'https:'].includes(url.protocol) || url.host !== window.location.host) return;

        const key = url.href;
        if (cache.has(key)) {
            const title = cache.get(key);
            if (title) anchor.textContent = title;
            return;
        }
        if (!waiting.has(key)) waiting.set(key, new Set());
        waiting.get(key).add(anchor);
        schedule();
    }

    function scan(root) {
        if (!(root instanceof Element)) return;
        if (root.matches('a')) addAnchor(root);
        root.querySelectorAll('a').forEach(addAnchor);
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        setTimeout(flush, 0);
    }

    function flush() {
        scheduled = false;
        const batch = new Map(Array.from(waiting.entries()).slice(0, 50));
        batch.forEach((_, url) => waiting.delete(url));
        if (!batch.size) return;

        window.apiFetch(window.LINK_TITLES_URL || '/link-titles/', {
            method: 'POST',
            body: { urls: Array.from(batch.keys()) },
        }).then(function(response) {
            if (!response.ok) throw new Error('Link title request failed');
            return response.json();
        }).then(function(data) {
            const titles = data.titles || {};
            batch.forEach(function(anchors, url) {
                const title = titles[url] || null;
                cache.set(url, title);
                if (title) anchors.forEach(function(anchor) {
                    if (anchor.isConnected) anchor.textContent = title;
                });
            });
        }).catch(function() {
            return null;
        }).finally(function() {
            if (waiting.size) schedule();
        });
    }

    window.initLocalLinkTitles = function(root) {
        scan(root);
        const observer = new MutationObserver(function(mutations) {
            mutations.forEach(function(mutation) {
                mutation.addedNodes.forEach(function(node) {
                    if (node instanceof Element) scan(node);
                });
            });
        });
        observer.observe(root, { childList: true, subtree: true });
        return observer;
    };

    window.wkOnReady(function() {
        const main = document.querySelector('main');
        if (main) window.initLocalLinkTitles(main);
    });
})();

// ============================================================
// Responsive controls — preserve one line through prioritized compaction.
// ============================================================
(function() {
    const containers = new Set();
    const toolbars = new Set();
    const stageClasses = [
        'tw-responsive-hide-inactive',
        'tw-responsive-hide-labels',
        'tw-responsive-wrap',
    ];
    let resizeScheduled = false;

    function isVisible(element) {
        return element.getClientRects().length > 0;
    }

    function clearStages(container) {
        stageClasses.forEach((className) => container.classList.remove(className));
    }

    function getResponsiveToolbarGroups(toolbar) {
        return Array.from(toolbar.children)
            .filter((child) => child.matches('[data-responsive-toolbar-group]') && isVisible(child));
    }

    function getToolbarControlWidth(toolbar, groups) {
        const gap = parseFloat(getComputedStyle(toolbar).columnGap) || 0;
        return groups.reduce((total, group) => {
            const width = group.getBoundingClientRect().width;
            return total + Math.max(width, group.scrollWidth);
        }, 0) + gap * (groups.length - 1);
    }

    function isToolbarLineWrapped(container) {
        if (!container.matches('[data-responsive-toolbar-group]')) return false;
        const toolbar = container.parentElement;
        if (!toolbar?.matches('[data-responsive-toolbar]')) return false;
        const groups = getResponsiveToolbarGroups(toolbar);
        if (groups.length < 2) return false;
        const tops = groups.map((group) => group.getBoundingClientRect().top);
        return Math.max(...tops) > Math.min(...tops) + 1;
    }

    function isToolbarLineTooWide(container) {
        if (!container.matches('[data-responsive-toolbar-group]')) return false;
        const toolbar = container.parentElement;
        if (!toolbar?.matches('[data-responsive-toolbar]')) return false;
        const groups = getResponsiveToolbarGroups(toolbar);
        return groups.length > 1
            && getToolbarControlWidth(toolbar, groups) > toolbar.clientWidth + 1;
    }

    function isDirectlyOverflowing(container) {
        return isVisible(container) && container.scrollWidth > container.clientWidth + 1;
    }

    function isOverflowing(container) {
        return isDirectlyOverflowing(container)
            || isToolbarLineWrapped(container)
            || isToolbarLineTooWide(container);
    }

    function isSidebarOverflowing(container) {
        return !container.matches('.tw-stepper-main')
            && !container.closest('.tw-toolbar')
            && isDirectlyOverflowing(container);
    }

    function anyDirectOverflow() {
        return Array.from(containers).some(isSidebarOverflowing);
    }

    function applyStage(className) {
        containers.forEach((container) => {
            if (isOverflowing(container)) container.classList.add(className);
        });
    }

    function relayout() {
        resizeScheduled = false;
        containers.forEach(clearStages);

        const sidebar = document.getElementById('sidebar');
        const canAutoCollapseSidebar = sidebar
            && !sidebar.classList.contains('tw-collapsed')
            && typeof window.matchMedia === 'function'
            && window.matchMedia('(min-width: 700px)').matches;
        const autoSidebarCollapsed = sidebar?.classList.contains('tw-auto-collapsed');
        const sidebarIcon = document.getElementById('sidebar-collapse-icon');
        const setAutoSidebar = (collapsed) => {
            sidebar?.classList.toggle('tw-auto-collapsed', collapsed);
            if (!sidebarIcon || sidebar?.classList.contains('tw-collapsed')) return;
            sidebarIcon.classList.toggle('fa-angles-left', !collapsed);
            sidebarIcon.classList.toggle('fa-angles-right', collapsed);
        };

        if (!canAutoCollapseSidebar) {
            setAutoSidebar(false);
        } else if (autoSidebarCollapsed && !anyDirectOverflow()) {
            setAutoSidebar(false);
            if (anyDirectOverflow()) setAutoSidebar(true);
        } else if (!autoSidebarCollapsed && anyDirectOverflow()) {
            setAutoSidebar(true);
        }

        applyStage('tw-responsive-hide-inactive');
        applyStage('tw-responsive-hide-labels');
        applyStage('tw-responsive-wrap');
    }

    function scheduleRelayout() {
        if (resizeScheduled) return;
        resizeScheduled = true;
        const schedule = window.requestAnimationFrame || window.setTimeout;
        schedule(relayout, 0);
    }

    function observe(container) {
        if (containers.has(container)) return;
        containers.add(container);
        if (typeof ResizeObserver === 'function') {
            const observer = new ResizeObserver(scheduleRelayout);
            observer.observe(container);
        }
    }

    function observeToolbar(toolbar) {
        if (toolbars.has(toolbar)) return;
        toolbars.add(toolbar);
        if (typeof ResizeObserver === 'function') {
            const observer = new ResizeObserver(scheduleRelayout);
            observer.observe(toolbar);
        }
    }

    window.initResponsiveControls = function(root) {
        if (!root) return;
        if (root.matches?.('[data-responsive-controls], [data-responsive-toolbar-group]')) observe(root);
        if (root.matches?.('[data-responsive-toolbar]')) observeToolbar(root);
        root.querySelectorAll?.('[data-responsive-controls], [data-responsive-toolbar-group]').forEach(observe);
        root.querySelectorAll?.('[data-responsive-toolbar]').forEach(observeToolbar);
        scheduleRelayout();
    };
    window.wkOnReady(function() {
        window.initResponsiveControls(document);
        const mutationObserver = new MutationObserver(function(mutations) {
            mutations.forEach(function(mutation) {
                mutation.addedNodes.forEach(function(node) {
                    if (node instanceof Element) window.initResponsiveControls(node);
                });
            });
        });
        if (document.body) mutationObserver.observe(document.body, {childList: true, subtree: true});
        window.addEventListener('resize', scheduleRelayout);
    });
})();

// ============================================================
// Topbar search: remember the last query in localStorage so the field
// isn't cleared when navigating between pages. Shared key with the
// search page's own input, see search.html and search-keys.js.
// ============================================================
window.wkOnReady(function() {
    var QUERY_KEY = window.WK_SEARCH_KEYS && window.WK_SEARCH_KEYS.QUERY;
    if (!QUERY_KEY) return;
    var input = document.getElementById('topbar-q');
    var form = document.getElementById('topbar-search-form');
    if (!input || !form) return;

    if (!input.value.trim()) {
        try {
            var stored = localStorage.getItem(QUERY_KEY);
            if (stored) input.value = stored;
        } catch (e) { /* storage unavailable */ }
    }

    form.addEventListener('submit', function() {
        try {
            var v = input.value.trim();
            if (v) localStorage.setItem(QUERY_KEY, v);
            else localStorage.removeItem(QUERY_KEY);
        } catch (e) { /* storage unavailable */ }
    });
});

// ============================================================
// Global notification permission banner handler - from base.html
// ============================================================
window.wkOnReady(function() {
    const banner = document.getElementById('notification-permission-banner');
    const blockedBanner = document.getElementById('notification-blocked-banner');
    if (!banner || !blockedBanner) return;

    function showBanner(el) {
        el.parentElement.style.setProperty('--banner-max-height', el.scrollHeight + 'px');
    }
    function hideBanner(el) {
        el.parentElement.style.setProperty('--banner-max-height', '0');
    }

    // max-height zamraża wysokość w pikselach. Po resize/obrocie tekst banera może
    // zawinąć się na więcej linii — przelicz zamrożoną wysokość pokazanych banerów,
    // żeby overflow:hidden nie przyciął dołu.
    window.addEventListener('resize', function() {
        [banner, blockedBanner].forEach(function(el) {
            var wrap = el.parentElement;
            if (wrap.style.getPropertyValue('--banner-max-height') && wrap.style.getPropertyValue('--banner-max-height') !== '0px') {
                wrap.style.setProperty('--banner-max-height', el.scrollHeight + 'px');
            }
        });
    });

    // Check if Notification API is supported
    if (!('Notification' in window)) {
        console.info('Notifications not supported');
        return;
    }

    // Check if user has already dismissed the banner
    const dismissed = localStorage.getItem('notification-banner-dismissed');
    const blockedDismissed = localStorage.getItem('notification-blocked-dismissed');

    // Show appropriate banner based on permission state
    if (Notification.permission === 'default' && !dismissed) {
        showBanner(banner);
    } else if (Notification.permission === 'denied' && !blockedDismissed) {
        showBanner(blockedBanner);
    }

    // Handle "Enable Notifications" button
    document.getElementById('enable-notifications-global')?.addEventListener('click', async function(e) {
        e.preventDefault();
        console.debug('Enable notifications clicked, current permission:', Notification.permission);

        try {
            // Request permission
            const permission = await Notification.requestPermission();
            console.debug('Permission result:', permission);

            if (permission === 'granted') {
                hideBanner(banner);
                localStorage.removeItem('notification-banner-dismissed');
                // Reload to initialize push notifications
                location.reload();
            } else if (permission === 'denied') {
                // Show blocked banner
                hideBanner(banner);
                showBanner(blockedBanner);
                // Remember that user denied
                localStorage.setItem('notification-blocked-dismissed', Date.now() + (30 * 24 * 60 * 60 * 1000));
            } else {
                // Permission is still 'default' - user dismissed the prompt
                console.debug('User dismissed the permission prompt');
            }
        } catch (error) {
            console.error('Error requesting notification permission:', error);
            // Show blocked banner on error
            hideBanner(banner);
            showBanner(blockedBanner);
        }
    });

    // Handle "Not now" button
    document.getElementById('dismiss-notifications-banner')?.addEventListener('click', function() {
        hideBanner(banner);
        // Remember dismissal for 7 days
        const dismissedUntil = Date.now() + (7 * 24 * 60 * 60 * 1000);
        localStorage.setItem('notification-banner-dismissed', dismissedUntil);
    });

    // Handle "Dismiss" button on blocked banner
    document.getElementById('dismiss-blocked-banner')?.addEventListener('click', function() {
        hideBanner(blockedBanner);
        // Remember dismissal for 30 days
        const dismissedUntil = Date.now() + (30 * 24 * 60 * 60 * 1000);
        localStorage.setItem('notification-blocked-dismissed', dismissedUntil);
    });

    // Check if dismissal has expired
    if (dismissed && parseInt(dismissed) < Date.now()) {
        localStorage.removeItem('notification-banner-dismissed');
        if (Notification.permission === 'default') {
            showBanner(banner);
        }
    }

    if (blockedDismissed && parseInt(blockedDismissed) < Date.now()) {
        localStorage.removeItem('notification-blocked-dismissed');
        if (Notification.permission === 'denied') {
            showBanner(blockedBanner);
        }
    }

    // ============================================================
    // Event form frequency toggle - from event_form.html
    // ============================================================
    const frequencyField = document.getElementById('id_frequency');
    const ordinalFieldsRow = document.getElementById('ordinal-fields-row');

    if (frequencyField && ordinalFieldsRow) {
        function toggleOrdinalFields() {
            ordinalFieldsRow.classList.toggle('tw-d-none', frequencyField.value !== 'monthly_ordinal');
        }

        // Initial state
        toggleOrdinalFields();

        // Listen for changes
        frequencyField.addEventListener('change', toggleOrdinalFields);
    }
});

// ============================================================
// Theme toggle — applyTheme exposed globally for other scripts
// ============================================================
window.wkOnReady(function() {
    const themeMedia = typeof window.matchMedia === 'function'
        ? window.matchMedia('(prefers-color-scheme: dark)')
        : {matches: false, addEventListener() {}};
    function resolveTheme(pref) {
        return pref === 'auto' ? (themeMedia.matches ? 'tokyo-night' : 'light') : pref;
    }
    window.applyTheme = function applyTheme(pref) {
        localStorage.setItem('app-theme', pref);
        const theme = pref === 'light' ? 'light' : pref === 'auto' ? resolveTheme(pref) : 'tokyo-night';
        document.documentElement.setAttribute('data-theme', theme);
    }
    // Preferencja 'auto' podąża za zmianą motywu systemu operacyjnego.
    themeMedia.addEventListener('change', function() {
        if ((localStorage.getItem('app-theme') || 'auto') === 'auto') applyTheme('auto');
    });

    const btn = document.getElementById('theme-toggle-btn');
    if (btn) {
        btn.addEventListener('click', function() {
            const current = document.documentElement.getAttribute('data-theme');
            const next = current === 'light' ? 'dark' : 'light';
            applyTheme(next);
            const url = btn.dataset.url;
            if (url) {
                window.apiFetch(url, {
                    method: 'POST',
                    body: { value: next },
                }).catch(() => {});
            }
        });
    }
});

window.wkOnReady(function() {
    /* ── nawigacja kafelków do szczegółów ── */
    document.addEventListener('click', function(e) {
        if (e.button !== 0 || e.target.closest('a, button')) return;
        var card = e.target.closest('[data-detail-url]');
        if (!card) return;
        window.wkNavigate(card.dataset.detailUrl);
    });
    document.addEventListener('auxclick', function(e) {
        if (e.button !== 1 || e.target.closest('a, button')) return;
        var card = e.target.closest('[data-detail-url]');
        if (!card) return;
        window.open(card.dataset.detailUrl, '_blank', 'noopener,noreferrer');
    });
    document.addEventListener('keydown', function(e) {
        if (e.key !== 'Enter' && e.key !== ' ') return;
        if (document.activeElement.closest('a, button, input, select, textarea')) return;
        var card = document.activeElement.closest('[data-detail-url]');
        if (!card) return;
        e.preventDefault();
        window.wkNavigate(card.dataset.detailUrl);
    });
});

// ============================================================
// PagePrefs — globalny system zapamiętywania ustawień strony
// ------------------------------------------------------------
// Per-scope JSON w localStorage: { view, views, tab, lastUrl, tabUrls }
//   - scope ustawia szablon przez `data-prefs-scope` na <html>
//   - aktywne filtry są częścią URL-a, nie osobnym stanem PagePrefs
//   - dla glosowan scope jest wzbogacany o podstronę (glosowania:proposition)
//   - lastUrl przywraca ostatnią ścieżkę modułu; tabUrls zachowuje URL-e kart
//   - widok lista/grid/compact: data-view="list|grid|compact" + [data-view-container]
//   - tab persistence: Tailwind tabs auto-wired
// ============================================================
(function() {
    'use strict';

    var KEY_PREFIX = 'wikikracja:prefs:';

    function baseScope() {
        return document.documentElement.dataset.prefsScope || '';
    }

    function scope() {
        var base = baseScope();
        if (!base) return '';
        var multiPage = ['glosowania', 'bookkeeping', 'obywatele'];
        if (multiPage.indexOf(base) !== -1) {
            var pathParts = window.location.pathname.split('/').filter(Boolean);
            var subpage = pathParts[pathParts.length - 1] || '';
            if (subpage && subpage !== base) return base + ':' + subpage;
        }
        return base;
    }

    function read(scopeName) {
        var s = scopeName || scope();
        if (!s) return {};
        try {
            var data = JSON.parse(localStorage.getItem(KEY_PREFIX + s) || '{}');
            return data && typeof data === 'object' && !Array.isArray(data) ? data : {};
        }
        catch (e) { return {}; }
    }

    function writeData(scopeName, data) {
        if (!scopeName) return;
        localStorage.setItem(KEY_PREFIX + scopeName, JSON.stringify(data));
    }

    function writeTo(scopeName, patch) {
        if (!scopeName) return;
        writeData(scopeName, Object.assign(read(scopeName), patch));
    }

    function write(patch) {
        writeTo(scope(), patch);
    }

    function clear() {
        var s = scope();
        if (s) localStorage.removeItem(KEY_PREFIX + s);
    }

    function applyView(mode) {
        var container = document.querySelector('[data-view-container]');
        if (!container) return;
        container.classList.remove('tw-view-grid', 'tw-view-compact');
        if (mode === 'grid') container.classList.add('tw-view-grid');
        else if (mode === 'compact') container.classList.add('tw-view-compact');
        document.querySelectorAll('[data-view]').forEach(function(btn) {
            btn.classList.toggle('tw-active', btn.dataset.view === mode);
        });

        // Show/hide view-specific sections (used by events and other atypical views)
        var viewOnlyEls = container.querySelectorAll('[data-view-only]');
        if (viewOnlyEls.length) {
            viewOnlyEls.forEach(function(el) {
                var show = el.dataset.viewOnly === mode;
                el.classList.toggle('tw-d-none', !show);
                if (show) {
                    if (mode === 'grid') el.classList.add('tw-view-grid');
                    else if (mode === 'compact') el.classList.add('tw-view-compact');
                } else {
                    el.classList.remove('tw-view-grid', 'tw-view-compact');
                }
            });
        }
    }

    function setView(mode) {
        applyView(mode);
        var data = read();
        var tab = new URLSearchParams(window.location.search).get('tab');
        if (tab) {
            var views = data.views || {};
            views[tab] = mode;
            write({ view: mode, views: views });
        } else {
            write({ view: mode });
        }
    }

    function saveCurrentUrl(force) {
        var b = baseScope();
        if (!b || !pathMatchesScope(window.location.pathname, b)) return;
        var s = scope();
        if (!s) return;
        var currentUrl = window.location.pathname + window.location.search;
        var queryTab = new URLSearchParams(window.location.search).get('tab');
        var pageTab = queryTab || document.documentElement.dataset.prefsTab;
        var parentPatch = {};
        if (pageTab) {
            var tabUrls = read(b).tabUrls || {};
            tabUrls[pageTab] = currentUrl;
            parentPatch.tabUrls = tabUrls;
        }
        var canSaveParentUrl = b !== 'bookkeeping' || document.documentElement.dataset.prefsTab;
        if (canSaveParentUrl && (force || s !== b || window.location.search || document.documentElement.dataset.prefsTab)) {
            parentPatch.lastUrl = currentUrl;
        }
        if (Object.keys(parentPatch).length) writeTo(b, parentPatch);
    }

    // One-shot migracja starych kluczy → nowy format JSON per scope
    function migrateLegacyKeys() {
        var migrations = {
            'tasks':      [{ k: 'tasks_view',     p: 'view' }, { k: 'tasks_tab', p: 'tab' }],
            'glosowania': [{ k: 'proposals_view', p: 'view' }],
            'board':      [{ k: 'board_view',     p: 'view' }],
            'activity':   [{ k: 'activity_view',  p: 'view' }]
        };
        Object.keys(migrations).forEach(function(scopeName) {
            var newKey = KEY_PREFIX + scopeName;
            if (localStorage.getItem(newKey) !== null) return; // już zmigrowano
            var data = {};
            var found = false;
            migrations[scopeName].forEach(function(m) {
                var v = localStorage.getItem(m.k);
                if (v !== null) { data[m.p] = v; found = true; }
            });
            if (found) {
                localStorage.setItem(newKey, JSON.stringify(data));
                migrations[scopeName].forEach(function(m) { localStorage.removeItem(m.k); });
            }
        });
    }

    function pathMatchesPreferenceScope(path, scopeName) {
        if (!pathMatchesScope(path, scopeName)) return false;
        var subpage = String(scopeName || '').split(':')[1];
        if (!subpage) return true;
        var pathParts = String(path || '').split(/[?#]/, 1)[0].split('/').filter(Boolean);
        return pathParts[pathParts.length - 1] === subpage;
    }

    function isScopedUrl(value, scopeName) {
        if (typeof value !== 'string' || !value) return false;
        try {
            var url = new URL(value, window.location.href);
            return url.origin === window.location.origin && pathMatchesPreferenceScope(url.pathname, scopeName);
        } catch (e) {
            return false;
        }
    }

    function legacyFiltersUrl(scopeName, filters, baseHref) {
        if (typeof filters !== 'string' || filters.charAt(0) !== '?' || filters === '?') return '';
        try {
            var url;
            if (scope() === scopeName && pathMatchesPreferenceScope(window.location.pathname, scopeName)) {
                url = new URL(window.location.pathname, window.location.href);
                url.search = window.location.search || filters;
            } else {
                url = new URL(baseHref, window.location.href);
                if (url.search) return '';
                url.search = filters;
            }
            if (url.origin !== window.location.origin || !pathMatchesPreferenceScope(url.pathname, scopeName)) return '';
            return url.pathname + url.search + url.hash;
        } catch (e) {
            return '';
        }
    }

    function migrateLegacyCurrentFilters() {
        var b = baseScope();
        var s = scope();
        if (!b || !s) return false;

        var scopeData = read(s);
        if (!Object.prototype.hasOwnProperty.call(scopeData, 'filters')) return false;

        var migratedUrl = legacyFiltersUrl(s, scopeData.filters, window.location.pathname + window.location.search);
        var parentData = s === b ? scopeData : read(b);
        var hasValidLastUrl = isScopedUrl(parentData.lastUrl, b);
        var migrated = Boolean(migratedUrl && (!hasValidLastUrl || window.location.search));
        if (migrated) {
            parentData.lastUrl = migratedUrl;
            var query = new URL(migratedUrl, window.location.href).searchParams;
            var tab = query.get('tab') || document.documentElement.dataset.prefsTab;
            if (tab) {
                var tabUrls = parentData.tabUrls || {};
                tabUrls[tab] = migratedUrl;
                parentData.tabUrls = tabUrls;
            }
        }

        delete scopeData.filters;
        if (s === b) writeData(b, parentData);
        else {
            writeData(s, scopeData);
            if (migrated) writeData(b, parentData);
        }
        return Boolean(migratedUrl);
    }

    function restoreTabUrls() {
        var b = baseScope();
        if (!b) return;
        var currentScope = scope();
        var scopeData = read(currentScope);
        var baseData = read(b);
        var tabUrls = Object.assign({}, baseData.tabUrls || {}, scopeData.tabUrls || {});
        var legacyFiltersByTab = Object.assign({}, baseData.filtersByTab || {}, scopeData.filtersByTab || {});
        var migratedTabUrls = false;
        document.querySelectorAll('[data-prefs-tab]').forEach(function(link) {
            var tab = link.dataset.prefsTab;
            var savedUrl = tabUrls[tab];
            if (!savedUrl && legacyFiltersByTab[tab]) {
                try {
                    var legacyUrl = new URL(link.href, window.location.href);
                    legacyUrl.search = legacyFiltersByTab[tab];
                    savedUrl = legacyUrl.pathname + legacyUrl.search + legacyUrl.hash;
                    if (pathMatchesScope(savedUrl, b)) {
                        tabUrls[tab] = savedUrl;
                        migratedTabUrls = true;
                    }
                } catch (e) {}
            }
            if (!savedUrl || !pathMatchesScope(savedUrl, b)) return;
            try {
                var url = new URL(savedUrl, window.location.href);
                if (url.origin === window.location.origin) link.href = url.pathname + url.search + url.hash;
            } catch (e) {}
        });
        var hasLegacyBase = Object.prototype.hasOwnProperty.call(baseData, 'filtersByTab');
        var hasLegacyScope = currentScope !== b && Object.prototype.hasOwnProperty.call(scopeData, 'filtersByTab');
        if (migratedTabUrls) baseData.tabUrls = tabUrls;
        if (hasLegacyBase) delete baseData.filtersByTab;
        if (hasLegacyScope) delete scopeData.filtersByTab;
        if (migratedTabUrls || hasLegacyBase) writeData(b, baseData);
        if (hasLegacyScope) writeData(currentScope, scopeData);
    }

    function init() {
        if (!scope()) return;

        // 1. Widok lista/grid/compact per zakładka, fallback na globalny view
        var data = read();
        var tab = new URLSearchParams(window.location.search).get('tab');
        var container = document.querySelector('[data-view-container]');
        var defaultView = (container && container.dataset.defaultView) || 'list';
        var savedView = (tab && data.views && data.views[tab]) || data.view || defaultView;
        var availableViews = Array.from(document.querySelectorAll('[data-view]')).map(function(b) { return b.dataset.view; });
        if (availableViews.length && availableViews.indexOf(savedView) === -1) {
            savedView = availableViews[0];
        }
        applyView(savedView);

        // URL changes are saved explicitly by their owner or after an HTMX page swap.
        var migratedLegacyUrl = migrateLegacyCurrentFilters();
        if (!migratedLegacyUrl) saveCurrentUrl();
        restoreTabUrls();

        // 4. Auto-wire view toggle buttons
        document.querySelectorAll('[data-view]').forEach(function(btn) {
            if (btn.dataset.pagePrefsViewInitialized === 'true') return;
            btn.dataset.pagePrefsViewInitialized = 'true';
            btn.addEventListener('click', function(e) {
                e.preventDefault();
                setView(btn.dataset.view);
            });
        });

        // 5. Tab persistence (Tailwind tabs) w tym samym JSON
        var savedTab = read().tab;
        if (savedTab && typeof TwTab !== 'undefined') {
            var trigger = document.querySelector('[data-tw-target="#' + savedTab + '"]');
            if (trigger) TwTab.getOrCreateInstance(trigger).show();
        }
        document.querySelectorAll('button[data-tw-toggle="tab"]').forEach(function(tab) {
            if (tab.dataset.pagePrefsTabInitialized === 'true') return;
            tab.dataset.pagePrefsTabInitialized = 'true';
            tab.addEventListener('shown.tw.tab', function(e) {
                var targetId = e.target.getAttribute('data-tw-target').substring(1);
                write({ tab: targetId });
            });
        });
    }

    function normalizeBookkeepingLastUrl(lastUrl) {
        var match = String(lastUrl).match(/^\/bookkeeping\/(transaction|partner|category|asset)\/[^/?]+(?:\/[^?]*)?(\?.*)?$/);
        if (!match) return lastUrl;
        return '/bookkeeping/' + match[1] + '/' + (match[2] || '');
    }

    function pathMatchesScope(path, scopeName) {
        var scopeRoot = String(scopeName || '').split(':')[0];
        var pathname = String(path || '').split(/[?#]/, 1)[0];
        var pathRoot = pathname.split('/').filter(Boolean)[0] || '';
        return Boolean(scopeRoot && pathRoot === scopeRoot);
    }

    function patchSidebarLinks() {
        document.querySelectorAll('[data-prefs-link-scope]').forEach(function(link) {
            var scopeName = link.dataset.prefsLinkScope;
            if (!scopeName) return;
            var data = read(scopeName);
            var base = link.dataset.prefsBaseHref || link.getAttribute('href') || '';
            if (Object.prototype.hasOwnProperty.call(data, 'filters')) {
                if (!isScopedUrl(data.lastUrl, scopeName)) {
                    var migratedUrl = legacyFiltersUrl(scopeName, data.filters, base);
                    if (migratedUrl) data.lastUrl = migratedUrl;
                }
                delete data.filters;
                writeData(scopeName, data);
            }
            if (data && data.lastUrl && pathMatchesScope(data.lastUrl, scopeName)) {
                var lastUrl = scopeName === 'bookkeeping' ? normalizeBookkeepingLastUrl(data.lastUrl) : data.lastUrl;
                link.setAttribute('href', lastUrl);
                return;
            }
            if (data && data.lastUrl) return;
        });
    }

    migrateLegacyKeys();

    window.PagePrefs = {
        init: init,
        setView: setView,
        applyView: applyView,
        read: read,
        write: write,
        clear: clear,
        saveCurrentUrl: saveCurrentUrl,
        patchSidebarLinks: patchSidebarLinks
    };

    window.wkOnReady(init);
    window.wkOnReady(patchSidebarLinks);
})();

document.addEventListener('click', function(event) {
    const chip = event.target.closest('.tw-category-chip');
    if (!chip) return;
    event.preventDefault();
    const category = chip.dataset.category;
    const url = new URL(window.location);
    if (url.searchParams.get('category') === category) {
        url.searchParams.delete('category');
    } else {
        url.searchParams.set('category', category);
    }
    window.wkNavigate(url.toString());
});
document.addEventListener('change', function(event) {
    const yearSelect = event.target.closest('#yearSelect');
    if (!yearSelect) return;
    const reportListUrl = yearSelect.dataset.reportListUrl;
    if (reportListUrl) {
        window.wkNavigate(reportListUrl + '?year=' + encodeURIComponent(yearSelect.value));
    }
});

window.initSidebarControls = function() {
    const sidebar = document.getElementById('sidebar');
    const toggle = document.getElementById('sidebar-toggle');
    const overlay = document.getElementById('sidebar-overlay');
    const closeBtn = document.getElementById('sidebar-close-btn');
    const mainArea = document.querySelector('.tw-main-area');
    const collapseButton = document.getElementById('sidebar-collapse-btn');
    const collapseIcon = document.getElementById('sidebar-collapse-icon');
    if (!sidebar) return;

    function setSidebarOpen(open) {
        sidebar.classList.toggle('tw-sidebar-open', open);
        if (overlay) overlay.classList.toggle('tw-d-none', !open);
    }

    if (toggle && toggle.dataset.sidebarToggleInitialized !== 'true') {
        toggle.dataset.sidebarToggleInitialized = 'true';
        toggle.addEventListener('click', function() {
            setSidebarOpen(!sidebar.classList.contains('tw-sidebar-open'));
        });
    }
    if (closeBtn && closeBtn.dataset.sidebarToggleInitialized !== 'true') {
        closeBtn.dataset.sidebarToggleInitialized = 'true';
        closeBtn.addEventListener('click', function() { setSidebarOpen(false); });
    }
    if (overlay && overlay.dataset.sidebarToggleInitialized !== 'true') {
        overlay.dataset.sidebarToggleInitialized = 'true';
        overlay.addEventListener('click', function() { setSidebarOpen(false); });
    }

    const STORAGE_KEY = 'sidebar_collapsed';
    function applyState(collapsed) {
        if (collapsed) {
            sidebar.classList.add('tw-collapsed');
            mainArea?.classList.add('tw-sidebar-collapsed');
            collapseIcon?.classList.replace('fa-angles-left', 'fa-angles-right');
        } else {
            sidebar.classList.remove('tw-collapsed');
            mainArea?.classList.remove('tw-sidebar-collapsed');
            collapseIcon?.classList.replace('fa-angles-right', 'fa-angles-left');
        }
    }
    applyState(localStorage.getItem(STORAGE_KEY) === 'true');
    if (collapseButton && collapseButton.dataset.sidebarCollapseInitialized !== 'true') {
        collapseButton.dataset.sidebarCollapseInitialized = 'true';
        collapseButton.addEventListener('click', function() {
            const isCollapsed = sidebar.classList.contains('tw-collapsed');
            applyState(!isCollapsed);
            localStorage.setItem(STORAGE_KEY, String(!isCollapsed));
        });
    }

    if (!window.wkSidebarTouchHandlersInitialized) {
        window.wkSidebarTouchHandlersInitialized = true;
        const MIN_DX = 60;
        let startX = 0;
        let startY = 0;
        let tracking = false;
        document.addEventListener('touchstart', function(event) {
            const currentSidebar = document.getElementById('sidebar');
            if (!currentSidebar || !window.wkMobileMedia?.matches || event.touches.length !== 1) return;
            if (event.target.closest('input, textarea, select, [contenteditable]')) return;
            if (!currentSidebar.classList.contains('tw-sidebar-open') || !currentSidebar.contains(event.target)) return;
            tracking = true;
            startX = event.touches[0].clientX;
            startY = event.touches[0].clientY;
        }, {passive: true});
        document.addEventListener('touchend', function(event) {
            if (!tracking) return;
            tracking = false;
            const dx = event.changedTouches[0].clientX - startX;
            const dy = event.changedTouches[0].clientY - startY;
            if (Math.abs(dy) <= Math.abs(dx) && dx <= -MIN_DX) {
                document.getElementById('sidebar')?.classList.remove('tw-sidebar-open');
                document.getElementById('sidebar-overlay')?.classList.add('tw-d-none');
            }
        }, {passive: true});
    }
};
window.wkOnReady(window.initSidebarControls);
document.addEventListener('wk:page-content-loaded', function() {
    window.initSidebarControls();
});

// ============================================================
// Mark activity feed items as read - shared function
// ============================================================
window.initActivityFeedMarkRead = function(containerSelector, linkSelector) {
    var container = document.querySelector(containerSelector);
    if (!container) return;

    container.addEventListener('click', function(e) {
        if (e.button !== 0) return;
        // Don't navigate when the user clicked the read/unread toggle.
        if (e.target.closest('.tw-feed-toggle')) return;

        var link = e.target.closest(linkSelector);
        if (!link) return;
        e.preventDefault();
        var contentType = link.getAttribute('data-content-type');
        var objectId = link.getAttribute('data-object-id');
        var url = link.getAttribute('href') || link.getAttribute('data-url');
        if (!contentType || !objectId || !url) {
            if (url) window.wkNavigate(url);
            return;
        }
        window.apiFetch(window.MARK_AS_READ_URL || '/mark-as-read/', {
            method: 'POST',
            body: new URLSearchParams({
                content_type: contentType,
                object_id: objectId
            })
        }).finally(function() {
            window.wkNavigate(url);
        });
    });

    container.addEventListener('auxclick', function(e) {
        if (e.button !== 1 || e.target.closest('a, button, .tw-feed-toggle')) return;
        var link = e.target.closest(linkSelector);
        var url = link && (link.getAttribute('href') || link.getAttribute('data-url'));
        if (url) window.open(url, '_blank', 'noopener,noreferrer');
    });
};

// Aktualizuje licznik "(n)" w toolbarze filtrów; ukrywa badge przy 0.
function updateCountBadge(selector, delta) {
    var counter = document.querySelector(selector);
    if (!counter) return;
    var current = parseInt(counter.textContent.replace(/[()]/g, ''), 10) || 0;
    var next = Math.max(0, current + delta);
    if (next === 0) {
        counter.textContent = '';
        counter.classList.add('tw-d-none');
    } else {
        counter.textContent = '(' + next + ')';
        counter.classList.remove('tw-d-none');
    }
}

// ============================================================
// Toggle activity feed items read/unread - small per-row control
// ============================================================
window.initActivityFeedToggleRead = function(containerSelector) {
    var container = document.querySelector(containerSelector);
    if (!container) return;

    function toggle(btn) {
        var contentType = btn.getAttribute('data-content-type');
        var objectId = btn.getAttribute('data-object-id');
        var isRead = btn.getAttribute('data-is-read') === 'true';
        if (!contentType || !objectId) return;

        var url = isRead
            ? (window.MARK_UNREAD_URL || '/mark-unread/')
            : (window.MARK_AS_READ_URL || '/mark-as-read/');

        window.apiFetch(url, {
            method: 'POST',
            body: new URLSearchParams({
                content_type: contentType,
                object_id: objectId
            })
        }).then(function(r) { return r.json(); }).then(function(data) {
            if (!data.success) return;

            var row = btn.closest('.tw-feed-row');
            var newRead = !isRead;
            btn.setAttribute('data-is-read', newRead ? 'true' : 'false');

            // Update icon, title and aria-label
            var icon = btn.querySelector('i');
            var readTitle = btn.getAttribute('data-mark-read-title') || 'Mark as read';
            var unreadTitle = btn.getAttribute('data-mark-unread-title') || 'Mark as unread';
            var label = newRead ? unreadTitle : readTitle;
            if (icon) {
                icon.classList.toggle('fa-eye', !newRead);
                icon.classList.toggle('fa-eye-slash', newRead);
            }
            btn.setAttribute('title', label);
            btn.setAttribute('aria-label', label);

            if (row) {
                // Visual unread styling
                if (newRead) {
                    row.classList.remove('tw-unread-row');
                    var title = row.querySelector('.tw-feed-title');
                    if (title) title.classList.remove('tw-font-semibold');
                } else {
                    row.classList.add('tw-unread-row');
                    var title = row.querySelector('.tw-feed-title');
                    if (title) title.classList.add('tw-font-semibold');
                }

                // For chat rooms, also show/hide the message-count badge
                if (row.getAttribute('data-content-type') === 'room_messages') {
                    var chatCount = row.querySelector('.tw-chat-message-count');
                    if (chatCount) {
                        chatCount.classList.toggle('tw-d-none', newRead);
                    }
                }
            }

            // If the user is filtering to unread only and just marked as read,
            // reload so the row disappears from the filtered list.
            if (newRead && window.ACTIVITY_FILTER_UNREAD) {
                window.wkNavigate(window.location.href);
                return;
            }

            // Update unread counter badge in the filter toolbar
            updateCountBadge('#unread-count-badge', newRead ? -1 : 1);
        }).catch(function(err) {
            console.error('toggle_read failed:', err);
        });
    }

    container.addEventListener('click', function(e) {
        if (e.button !== 0) return;
        var btn = e.target.closest('.tw-feed-toggle[data-is-read]');
        if (!btn) return;
        e.preventDefault();
        e.stopPropagation();
        toggle(btn);
    });

    container.addEventListener('keydown', function(e) {
        var btn = e.target.closest('.tw-feed-toggle[data-is-read]');
        if (!btn) return;
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            e.stopPropagation();
            toggle(btn);
        }
    });
};

// ============================================================
// Toggle activity feed item bookmarks
// ============================================================
window.initActivityFeedToggleBookmark = function(containerSelector) {
    var container = document.querySelector(containerSelector);
    if (!container) return;

    function toggle(btn) {
        var contentType = btn.getAttribute('data-bookmark-content-type') || btn.getAttribute('data-content-type');
        var objectId = btn.getAttribute('data-bookmark-object-id') || btn.getAttribute('data-object-id');
        if (!contentType || !objectId) return;

        window.apiFetch(window.TOGGLE_BOOKMARK_URL || '/toggle-bookmark/', {
            method: 'POST',
            body: new URLSearchParams({
                content_type: contentType,
                object_id: objectId
            })
        }).then(function(r) { return r.json(); }).then(function(data) {
            if (!data.success) return;

            var isBookmarked = data.is_bookmarked;
            btn.setAttribute('data-is-bookmarked', isBookmarked ? 'true' : 'false');

            var icon = btn.querySelector('i');
            if (icon) {
                icon.classList.remove('far', 'fas', 'fa-star');
                icon.classList.add(isBookmarked ? 'fas' : 'far', 'fa-star');
            }

            var addTitle = btn.getAttribute('data-add-title') || 'Add bookmark';
            var removeTitle = btn.getAttribute('data-remove-title') || 'Remove bookmark';
            var title = isBookmarked ? removeTitle : addTitle;
            btn.setAttribute('title', title);
            btn.setAttribute('aria-label', title);

            if (window.ACTIVITY_FILTER_BOOKMARKS) {
                window.wkNavigate(window.location.href);
                return;
            }

            updateCountBadge('#bookmark-count-badge', isBookmarked ? 1 : -1);
        }).catch(function(err) {
            console.error('toggle_bookmark failed:', err);
        });
    }

    container.addEventListener('click', function(e) {
        if (e.button !== 0) return;
        var btn = e.target.closest('.tw-feed-toggle[data-is-bookmarked]');
        if (!btn) return;
        e.preventDefault();
        e.stopPropagation();
        toggle(btn);
    });

    container.addEventListener('keydown', function(e) {
        var btn = e.target.closest('.tw-feed-toggle[data-is-bookmarked]');
        if (!btn) return;
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            e.stopPropagation();
            toggle(btn);
        }
    });
};

// Toggle .expandable blocks — clicking the wrapper toggles open/close
// (only when overflow is detected and no text is selected).
function hasSelectedTextInside(container) {
    const selection = window.getSelection?.();
    if (!selection || selection.rangeCount === 0 || selection.isCollapsed) return false;
    if (!(selection.toString() || '').trim()) return false;
    const range = selection.getRangeAt(0);

    if (typeof range.intersectsNode === 'function') {
        try {
            return range.intersectsNode(container);
        } catch (err) {
            // Fall through to compatibility checks below.
        }
    }

    if (container.contains(range.startContainer) || container.contains(range.endContainer)) {
        return true;
    }

    const ancestor = range.commonAncestorContainer;
    const ancestorEl = ancestor.nodeType === Node.ELEMENT_NODE ? ancestor : ancestor.parentElement;
    return !!(ancestorEl && container.contains(ancestorEl));
}

document.addEventListener('click', function(e) {
    if (e.button !== 0 || e.target.closest('a, button')) return;
    const el = e.target.closest('.tw-expandable');
    if (!el?.classList.contains('tw-has-overflow')) return;
    const body = el.querySelector('.tw-expandable-body');
    if (body && hasSelectedTextInside(body)) return;
    el.classList.toggle('tw-is-open');
});

// Live countdown for surveys — updates [data-countdown] every second without seconds.
window.initCountdowns = function() {
    function formatRemaining(ms) {
        var totalSeconds = Math.max(0, Math.floor(ms / 1000));
        var days = Math.floor(totalSeconds / 86400);
        var hours = Math.floor((totalSeconds % 86400) / 3600);
        var minutes = Math.floor((totalSeconds % 3600) / 60);
        var parts = [];
        if (days > 0) {
            parts.push(days + ' ' + (days === 1 ? 'dzień' : 'dni'));
        }
        parts.push(
            String(hours).padStart(2, '0') + ':' +
            String(minutes).padStart(2, '0')
        );
        return parts.join(' ');
    }

    function update() {
        var now = Date.now();
        document.querySelectorAll('[data-countdown]').forEach(function (el) {
            var end = new Date(el.dataset.end.replace(/\.\d+/, '')).getTime();
            var remaining = end - now;
            el.textContent = formatRemaining(remaining);
        });
    }

    update();
    if (!window.wkCountdownTimer) window.wkCountdownTimer = window.setInterval(update, 1000);
};
window.wkOnReady(window.initCountdowns);
document.addEventListener('wk:page-content-loaded', window.initCountdowns);

// Apply CSS custom properties from data-* attributes (avoids inline styles in HTML)
window.initProgressIndicators = function(root) {
    (root || document).querySelectorAll('[data-progress]').forEach(function (el) {
        el.style.setProperty('--progress', el.dataset.progress + '%');
        if (el.getAttribute('role') === 'progressbar') {
            var progress = parseFloat(el.dataset.progress);
            if (!isNaN(progress)) {
                el.setAttribute('aria-valuenow', String(progress));
            }
        }
    });
};
window.wkOnReady(function() { window.initProgressIndicators(document); });
document.addEventListener('wk:page-content-loaded', function() {
    window.initProgressIndicators(document);
});

// ============================================================
// Quick links read-state (home page onboarding card)
// ============================================================
window.initQuickLinks = function() {
    var STORAGE_KEY = 'quick_links_read';
    var circles = document.querySelectorAll('.tw-quick-link-circle');
    if (!circles.length) return;

    function getReadLinks() {
        try {
            var stored = localStorage.getItem(STORAGE_KEY);
            return stored ? JSON.parse(stored) : [];
        } catch (e) { return []; }
    }

    function saveReadLinks(readLinks) {
        try { localStorage.setItem(STORAGE_KEY, JSON.stringify(readLinks)); } catch (e) {}
    }

    function toggleReadStatus(linkId) {
        var readLinks = getReadLinks();
        var index = readLinks.indexOf(linkId);
        if (index > -1) readLinks.splice(index, 1);
        else readLinks.push(linkId);
        saveReadLinks(readLinks);
        return readLinks;
    }

    function updateUI(readLinks) {
        var total = document.querySelectorAll('.tw-quick-link-row').length;
        var done = readLinks.length;

        document.querySelectorAll('.tw-quick-link-row').forEach(function (row) {
            var circle = row.querySelector('.tw-quick-link-circle');
            if (!circle) return;
            var linkId = parseInt(circle.dataset.linkId);
            var isRead = readLinks.indexOf(linkId) !== -1;

            row.classList.toggle('tw-is-read', isRead);
            circle.classList.toggle('tw-is-read', isRead);
            circle.classList.toggle('fas', isRead);
            circle.classList.toggle('fa-check-circle', isRead);
            circle.classList.toggle('far', !isRead);
            circle.classList.toggle('fa-circle', !isRead);
        });

        var bar = document.querySelector('#onboarding-card .tw-progress-bar');
        var label = document.querySelector('#onboarding-card .tw-progress-label');
        if (bar) {
            var pct = Math.round(done / total * 100);
            bar.dataset.progress = pct;
            bar.style.setProperty('--progress', pct + '%');
        }
        if (label) label.textContent = done + '/' + total;
    }

    var readLinks = getReadLinks();
    updateUI(readLinks);

    circles.forEach(function (circle) {
        if (circle.dataset.quickLinkInitialized === 'true') return;
        circle.dataset.quickLinkInitialized = 'true';
        circle.addEventListener('click', function (e) {
            if (e.button !== 0) return;
            e.preventDefault();
            e.stopPropagation();
            var linkId = parseInt(circle.dataset.linkId);
            updateUI(toggleReadStatus(linkId));
        });
    });

    document.querySelectorAll('.tw-quick-link-row a').forEach(function (link) {
        if (link.dataset.quickLinkInitialized === 'true') return;
        link.dataset.quickLinkInitialized = 'true';
        link.addEventListener('mousedown', function (e) {
            if (e.button !== 0) return;
            var row = link.closest('.tw-quick-link-row');
            if (!row) return;
            var circle = row.querySelector('.tw-quick-link-circle');
            if (!circle) return;
            var linkId = parseInt(circle.dataset.linkId);
            if (getReadLinks().indexOf(linkId) === -1) {
                updateUI(toggleReadStatus(linkId));
            }
        });
    });
};
window.wkOnReady(window.initQuickLinks);
document.addEventListener('wk:page-content-loaded', window.initQuickLinks);

// Shared chip filter logic for search/ and activity/ pages.
// Options: formId, storageKey, queryInputId, submitOnlyWithQuery, restore
window.initChipFilters = function(options) {
    options = options || {};
    var form = document.getElementById(options.formId);
    if (!form) return;

    var allBtn = form.querySelector('#sp-select-all');
    var cbs = form.querySelectorAll('.tw-chip-input:not([value="all"])');
    var qInput = options.queryInputId ? document.getElementById(options.queryInputId) : null;
    var restore = options.restore !== false;

    function setChip(cb, on) {
        cb.checked = on;
        var chip = cb.closest('.tw-chip');
        if (chip) {
            if (on) chip.classList.add('tw-chip--on');
            else chip.classList.remove('tw-chip--on');
        }
    }

    function syncSelectAll() {
        if (!allBtn) return;
        var allChecked = Array.prototype.every.call(cbs, function (cb) { return cb.checked; });
        setChip(allBtn.querySelector('.tw-chip-input'), allChecked);
    }

    function currentValues() {
        return Array.prototype.filter.call(cbs, function (cb) { return cb.checked; })
                                  .map(function (cb) { return cb.value; });
    }

    function saveValues() {
        if (!options.storageKey) return;
        try { localStorage.setItem(options.storageKey, JSON.stringify(currentValues())); } catch (e) { /* storage unavailable */ }
    }

    function loadValues() {
        if (!options.storageKey) return null;
        try { return JSON.parse(localStorage.getItem(options.storageKey)); } catch (e) { return null; }
    }

    function submitForm() {
        if (typeof form.requestSubmit === 'function') {
            form.requestSubmit();
        } else {
            form.submit();
        }
    }

    function shouldAutoSubmit() {
        return !options.submitOnlyWithQuery || (qInput && qInput.value.trim());
    }

    function tryAutoSubmit() {
        if (shouldAutoSubmit()) setTimeout(submitForm, 80);
    }

    if (allBtn) {
        allBtn.addEventListener('change', function () {
            var allCb = allBtn.querySelector('.tw-chip-input');
            var on = allCb.checked;
            setChip(allCb, on);
            cbs.forEach(function (cb) { setChip(cb, on); });
            saveValues();
            tryAutoSubmit();
        });
    }

    cbs.forEach(function (cb) {
        cb.addEventListener('change', function () {
            setChip(cb, cb.checked);
            syncSelectAll();
            saveValues();
            tryAutoSubmit();
        });
    });

    if (qInput && window.WK_SEARCH_KEYS) {
        form.addEventListener('submit', function () {
            try {
                var v = qInput.value.trim();
                if (v) localStorage.setItem(window.WK_SEARCH_KEYS.QUERY, v);
                else localStorage.removeItem(window.WK_SEARCH_KEYS.QUERY);
            } catch (e) { /* storage unavailable */ }
        });
    }

    if (restore && options.storageKey) {
        (function restoreFromStorage() {
            if (new URLSearchParams(window.location.search).has('filtered')) return;

            var changed = false;
            var stored = loadValues();
            if (Array.isArray(stored) && stored.length <= cbs.length) {
                cbs.forEach(function (cb) { setChip(cb, stored.indexOf(cb.value) !== -1); });
                syncSelectAll();
                changed = true;
            }

            if (qInput && !qInput.value.trim() && window.WK_SEARCH_KEYS) {
                try {
                    var storedQuery = localStorage.getItem(window.WK_SEARCH_KEYS.QUERY);
                    if (storedQuery) { qInput.value = storedQuery; changed = true; }
                } catch (e) { /* storage unavailable */ }
            }

            if (changed && shouldAutoSubmit()) tryAutoSubmit();
        })();
    }

    syncSelectAll();
};

window.initExclusiveInputs = function (root) {
    (root || document).querySelectorAll('[data-exclusive-group]').forEach(function (input) {
        if (input.dataset.exclusiveGroupInitialized === 'true') return;
        input.dataset.exclusiveGroupInitialized = 'true';
        input.addEventListener('change', function () {
            if (!input.checked) return;
            var group = input.dataset.exclusiveGroup;
            document.querySelectorAll('[data-exclusive-group]').forEach(function (other) {
                if (other !== input && other.dataset.exclusiveGroup === group && !other.disabled) other.checked = false;
            });
        });
    });
};

window.wkOnReady(window.initExclusiveInputs);

// ============================================================
// Argument form toggles (voting details) — handled by the shared
// `data-tw-toggle="collapse"` component (common/js/tw-collapse.js);
// `data-tw-autofocus` on the target focuses its first field on open.
// ============================================================

// ============================================================
// Citizen profile section toggles (lazy-loaded via AJAX)
// ============================================================
window.initCitizenProfileSections = function() {
    document.querySelectorAll('.tw-citizen-section-btn').forEach(function (btn) {
        if (btn.dataset.citizenSectionInitialized === 'true') return;
        btn.dataset.citizenSectionInitialized = 'true';
        btn.addEventListener('click', function () {
            var targetId = btn.dataset.target;
            var section = document.getElementById(targetId);
            if (!section) return;
            if (!section.classList.contains('tw-d-none')) return;
            document.querySelectorAll('.tw-citizen-section').forEach(function (s) { s.classList.add('tw-d-none'); });
            document.querySelectorAll('.tw-citizen-section-btn').forEach(function (b) { b.classList.remove('tw-active'); });
            btn.classList.add('tw-active');
            if (section.dataset.loaded) {
                section.classList.remove('tw-d-none');
                return;
            }
            section.innerHTML = '<div class="tw-p-3 tw-text-muted tw-text-sm">...</div>';
            section.classList.remove('tw-d-none');
            fetch(btn.dataset.url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } })
                .then(function (r) { return r.text(); })
                .then(function (html) {
                    section.innerHTML = html;
                    section.dataset.loaded = '1';
                });
        });
    });

    // Open the default section (Tasks) automatically when the profile loads.
    var defaultBtn = document.querySelector('.tw-citizen-section-btn[data-default="true"]')
                     || document.querySelector('.tw-citizen-section-btn');
    if (defaultBtn) defaultBtn.click();
};
window.wkOnReady(window.initCitizenProfileSections);
document.addEventListener('wk:page-content-loaded', window.initCitizenProfileSections);

// ============================================================
// Trim activity feed rows to fit card height (home + activity widgets)
// ============================================================
window.initActivityFeedLayout = function() {
    var body = document.getElementById('activity-feed-body');
    if (!body) return;
    var card = body.closest('.tw-card');
    if (!card) return;
    var rows = body.querySelectorAll('.tw-activity-feed-row');
    var more = document.getElementById('activity-feed-more');
    if (!rows.length) return;
    rows.forEach(function (row) { row.classList.remove('tw-d-none'); });
    if (more) more.classList.add('tw-d-none');
    var header = card.querySelector('.tw-card-header');
    var available = card.clientHeight - (header ? header.offsetHeight : 0);
    var used = 0;
    var hidden = false;
    var moreHeight = 20;
    for (var i = 0; i < rows.length; i++) {
        var remaining = rows.length - i - 1;
        if (used + rows[i].offsetHeight + (remaining ? moreHeight : 0) <= available) {
            used += rows[i].offsetHeight;
        } else {
            for (var j = i; j < rows.length; j++) rows[j].classList.add('tw-d-none');
            hidden = true;
            break;
        }
    }
    if (more) more.classList.toggle('tw-d-none', !hidden);
};
window.wkOnReady(window.initActivityFeedLayout);
document.addEventListener('wk:page-content-loaded', window.initActivityFeedLayout);
window.addEventListener('resize', function() {
    window.initActivityFeedLayout();
});

// ============================================================
// File upload size validation
// ============================================================
window.initFileSizeValidation = function(root) {
    (root || document).querySelectorAll('input[type="file"][data-max-size-mb]').forEach(function(input) {
        if (input.dataset.fileSizeInitialized === 'true') return;
        input.dataset.fileSizeInitialized = 'true';
        input.addEventListener('change', function() {
            var maxSizeMb = parseInt(input.dataset.maxSizeMb, 10);
            var errorTemplate = input.dataset.maxSizeError || 'File is too large (max %s MB).';
            var maxSizeBytes = maxSizeMb * 1000000;
            var invalidFiles = [];
            for (var i = 0; i < input.files.length; i++) {
                if (input.files[i].size > maxSizeBytes) {
                    invalidFiles.push(input.files[i].name);
                }
            }
            if (invalidFiles.length > 0) {
                var message = errorTemplate.replace('%s', maxSizeMb);
                if (window.showToast) {
                    window.showToast(message);
                } else {
                    alert(message);
                }
                input.value = '';
                input.classList.add('is-invalid');
            } else {
                input.classList.remove('is-invalid');
            }
        });
    });
};
window.wkOnReady(function() { window.initFileSizeValidation(document); });
document.addEventListener('wk:page-content-loaded', function() {
    window.initFileSizeValidation(document);
});

// ============================================================
// Topbar breadcrumb category
// ============================================================
(function() {
    function updateTopbarSubtitle() {
        var subtitle = document.getElementById('topbar-subtitle');
        var textEl = document.getElementById('topbar-subtitle-text');
        var linkEl = document.getElementById('topbar-subtitle-link');
        if (!subtitle || !textEl || !linkEl) return;

        var activeStep = document.querySelector('.tw-stepper-nav .tw-stepper-step-wrap.tw-active .tw-stepper-step');
        var categoryLabel = document.getElementById('catFilterLabel');
        var activeSort = document.querySelector('.tw-toolbar .tw-sort-btn.tw-active');

        var text = '';
        var href = '';
        if (activeStep) {
            text = activeStep.querySelector('.tw-stepper-step-label')?.textContent.trim() || '';
            href = activeStep.href;
        } else if (categoryLabel) {
            text = categoryLabel.textContent.trim();
        } else if (activeSort) {
            text = activeSort.querySelector('.tw-sort-btn-label')?.textContent.trim() || '';
            href = activeSort.href || '';
        }

        if (text && href) {
            textEl.textContent = text;
            linkEl.href = href;
            subtitle.classList.remove('tw-d-none');
        } else {
            subtitle.classList.add('tw-d-none');
        }
    }

    window.updateTopbarSubtitle = updateTopbarSubtitle;
    window.wkOnReady(updateTopbarSubtitle);
    document.addEventListener('wk:page-content-loaded', updateTopbarSubtitle);
})();