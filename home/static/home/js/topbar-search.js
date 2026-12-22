/**
 * Extracted from app.js as an independent browser module.
 * Loaded once from base.html; public window.* contracts are preserved.
 */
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
