/* Restore saved module URLs into sidebar links before first paint. */
(function() {
    if (window.PagePrefs && typeof window.PagePrefs.patchSidebarLinks === 'function') {
        window.PagePrefs.patchSidebarLinks();
    }
})();
