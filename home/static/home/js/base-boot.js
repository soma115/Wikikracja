/**
 * Base runtime configuration. Classic script because htmx and legacy window
 * contracts are configured synchronously in <head> before app.js executes.
 */
htmx.config.disableSelector = 'form:not([method="get"]), [hx-disable], [data-hx-disable]';
htmx.config.historyRestoreAsHxRequest = false;

window.LINK_TITLES_URL = document.documentElement.dataset.linkTitlesUrl;
window.TOGGLE_BOOKMARK_URL = document.documentElement.dataset.toggleBookmarkUrl;

(function() {
    var config = {};
    var element = document.getElementById('presence-config');
    if (element) {
        try {
            config = JSON.parse(element.textContent);
        } catch (e) {}
    }
    window.WK_PRESENCE_GREEN_MINUTES = Number(config.greenMinutes ?? document.documentElement.dataset.presenceGreenMinutes);
    window.WK_PRESENCE_YELLOW_DAYS = Number(config.yellowDays ?? document.documentElement.dataset.presenceYellowDays);
    window.WK_PRESENCE_I18N = config.i18n || {};
})();
