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
