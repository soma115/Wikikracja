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

    function init(forceSaveUrl) {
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
        if (!migratedLegacyUrl) saveCurrentUrl(forceSaveUrl);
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
