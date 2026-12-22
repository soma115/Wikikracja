/**
 * Extracted from app.js as an independent browser module.
 * Loaded once from base.html; public window.* contracts are preserved.
 */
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
