/**
 * Pre-render bootstrap. This file must stay a classic script: it runs before
 * the CSS is loaded to avoid a theme flash and to restore saved list URLs
 * before filters are painted.
 */
(function() {
    var root = document.documentElement;
    var preference = root.dataset.themePreference;
    if (preference) {
        localStorage.setItem('app-theme', preference);
    } else {
        preference = localStorage.getItem('app-theme') || 'auto';
    }
    var theme = preference === 'auto'
        ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'tokyo-night' : 'light')
        : preference === 'light' ? 'light' : 'tokyo-night';
    root.setAttribute('data-theme', theme);
    try {
        if (localStorage.getItem('wikikracja:citizens:hide-names') === 'true') {
            root.setAttribute('data-citizen-names-hidden', 'true');
        }
    } catch (e) {}
})();

(function() {
    if (window.location.search) return;
    var scope = document.documentElement.dataset.prefsScope;
    if (scope !== 'activity') return;
    try {
        var raw = localStorage.getItem('wikikracja:prefs:' + scope);
        if (!raw) return;
        var data = JSON.parse(raw);
        if (Object.prototype.hasOwnProperty.call(data, 'filters')) {
            if (!data.lastUrl && typeof data.filters === 'string' && data.filters.charAt(0) === '?' && data.filters !== '?') {
                var legacyUrl = new URL(window.location.pathname + data.filters, window.location.href);
                if (legacyUrl.origin === window.location.origin && legacyUrl.pathname === window.location.pathname) {
                    data.lastUrl = legacyUrl.pathname + legacyUrl.search;
                }
            }
            delete data.filters;
            localStorage.setItem('wikikracja:prefs:' + scope, JSON.stringify(data));
        }
        var savedUrl = data.lastUrl || '';
        if (!savedUrl) return;
        var url = new URL(savedUrl, window.location.href);
        if (url.origin === window.location.origin && url.pathname === window.location.pathname && url.search) {
            window.location.replace(url.pathname + url.search);
        }
    } catch (e) {}
})();
