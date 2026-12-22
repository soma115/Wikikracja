(function() {
    const pageAttributes = [
        'lang',
        'data-prefs-scope',
        'data-prefs-tab',
        'data-presence-green-minutes',
        'data-presence-yellow-days',
        'data-user-id',
        'data-theme-preference',
    ];
    let nextPageDocument = null;

    document.addEventListener('htmx:beforeSwap', function(event) {
        if (event.detail.target !== document.body || !event.detail.xhr?.responseText) return;
        nextPageDocument = new DOMParser().parseFromString(event.detail.xhr.responseText, 'text/html');
        if (
            !nextPageDocument.getElementById('global-citizens-audio-join') ||
            !nextPageDocument.getElementById('global-citizens-audio-mute')
        ) {
            event.detail.shouldSwap = false;
            console.warn('htmx boost fallback: full reload because the next page lacks persistent audio controls', {
                path: event.detail.xhr.responseURL || event.detail.pathInfo?.requestPath || window.location.href,
                hasJoin: Boolean(nextPageDocument.getElementById('global-citizens-audio-join')),
                hasMute: Boolean(nextPageDocument.getElementById('global-citizens-audio-mute')),
            });
            window.location.assign(
                event.detail.xhr.responseURL || event.detail.pathInfo?.requestPath || window.location.href
            );
            nextPageDocument = null;
        }
    });

    document.addEventListener('htmx:afterSettle', function(event) {
        if (event.detail.target !== document.body) return;
        if (nextPageDocument) {
            const currentRoot = document.documentElement;
            const nextRoot = nextPageDocument.documentElement;
            pageAttributes.forEach(function(name) {
                if (nextRoot.hasAttribute(name)) currentRoot.setAttribute(name, nextRoot.getAttribute(name));
                else currentRoot.removeAttribute(name);
            });
            document.body.className = nextPageDocument.body.className;
            const boostNavigation = nextPageDocument.body.getAttribute('hx-boost');
            if (boostNavigation === null) document.body.removeAttribute('hx-boost');
            else document.body.setAttribute('hx-boost', boostNavigation);
            nextPageDocument = null;
        }

        window.initSearchFocusRestore?.(document);
        window.initShiftRangeCheckboxes?.(document);
        window.initSelectAllCheckboxes?.(document);
        window.initExclusiveInputs?.(document);
        window.initSidebarControls?.();
        window.initFileSizeValidation?.(document);
        window.initResponsiveControls?.(document);
        const saveUrl = Boolean(event.detail.requestConfig?.elt?.closest('[data-prefs-save-url]'));
        window.PagePrefs?.init(saveUrl);
        window.PagePrefs?.patchSidebarLinks();
        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
    });
})();

window.wkNavigate = function(url) {
    const target = new URL(url, window.location.href);
    if (target.origin !== window.location.origin || !window.htmx) {
        window.location.assign(target.href);
        return;
    }
    window.htmx.ajax('GET', target.href, {
        target: 'body',
        swap: 'innerHTML',
        push: target.href,
    });
};
