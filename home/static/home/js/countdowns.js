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
