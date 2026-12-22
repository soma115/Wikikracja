/**
 * Extracted from app.js as an independent browser module.
 * Loaded once from base.html; public window.* contracts are preserved.
 */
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
