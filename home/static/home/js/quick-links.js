/**
 * Extracted from app.js as an independent browser module.
 * Loaded once from base.html; public window.* contracts are preserved.
 */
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
