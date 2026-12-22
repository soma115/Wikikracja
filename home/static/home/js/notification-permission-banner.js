// ============================================================
// Global notification permission banner handler - from base.html
// ============================================================
window.initNotificationPermissionBanner = function() {
    const banner = document.getElementById('notification-permission-banner');
    const blockedBanner = document.getElementById('notification-blocked-banner');
    if (!banner || !blockedBanner) return;

    function showBanner(el) {
        el.parentElement.style.setProperty('--banner-max-height', el.scrollHeight + 'px');
    }
    function hideBanner(el) {
        el.parentElement.style.setProperty('--banner-max-height', '0');
    }

    // max-height zamraża wysokość w pikselach. Po resize/obrocie tekst banera może
    // zawinąć się na więcej linii — przelicz zamrożoną wysokość pokazanych banerów,
    // żeby overflow:hidden nie przyciął dołu.
    window.addEventListener('resize', function() {
        [banner, blockedBanner].forEach(function(el) {
            var wrap = el.parentElement;
            if (wrap.style.getPropertyValue('--banner-max-height') && wrap.style.getPropertyValue('--banner-max-height') !== '0px') {
                wrap.style.setProperty('--banner-max-height', el.scrollHeight + 'px');
            }
        });
    });

    // Check if Notification API is supported
    if (!('Notification' in window)) {
        console.info('Notifications not supported');
        return;
    }

    // Check if user has already dismissed the banner
    const dismissed = localStorage.getItem('notification-banner-dismissed');
    const blockedDismissed = localStorage.getItem('notification-blocked-dismissed');

    // Show appropriate banner based on permission state
    if (Notification.permission === 'default' && !dismissed) {
        showBanner(banner);
    } else if (Notification.permission === 'denied' && !blockedDismissed) {
        showBanner(blockedBanner);
    }

    // Handle "Enable Notifications" button
    document.getElementById('enable-notifications-global')?.addEventListener('click', async function(e) {
        e.preventDefault();
        console.debug('Enable notifications clicked, current permission:', Notification.permission);

        try {
            // Request permission
            const permission = await Notification.requestPermission();
            console.debug('Permission result:', permission);

            if (permission === 'granted') {
                hideBanner(banner);
                localStorage.removeItem('notification-banner-dismissed');
                // Reload to initialize push notifications
                location.reload();
            } else if (permission === 'denied') {
                // Show blocked banner
                hideBanner(banner);
                showBanner(blockedBanner);
                // Remember that user denied
                localStorage.setItem('notification-blocked-dismissed', Date.now() + (30 * 24 * 60 * 60 * 1000));
            } else {
                // Permission is still 'default' - user dismissed the prompt
                console.debug('User dismissed the permission prompt');
            }
        } catch (error) {
            console.error('Error requesting notification permission:', error);
            // Show blocked banner on error
            hideBanner(banner);
            showBanner(blockedBanner);
        }
    });

    // Handle "Not now" button
    document.getElementById('dismiss-notifications-banner')?.addEventListener('click', function() {
        hideBanner(banner);
        // Remember dismissal for 7 days
        const dismissedUntil = Date.now() + (7 * 24 * 60 * 60 * 1000);
        localStorage.setItem('notification-banner-dismissed', dismissedUntil);
    });

    // Handle "Dismiss" button on blocked banner
    document.getElementById('dismiss-blocked-banner')?.addEventListener('click', function() {
        hideBanner(blockedBanner);
        // Remember dismissal for 30 days
        const dismissedUntil = Date.now() + (30 * 24 * 60 * 60 * 1000);
        localStorage.setItem('notification-blocked-dismissed', dismissedUntil);
    });

    // Check if dismissal has expired
    if (dismissed && parseInt(dismissed) < Date.now()) {
        localStorage.removeItem('notification-banner-dismissed');
        if (Notification.permission === 'default') {
            showBanner(banner);
        }
    }

    if (blockedDismissed && parseInt(blockedDismissed) < Date.now()) {
        localStorage.removeItem('notification-blocked-dismissed');
        if (Notification.permission === 'denied') {
            showBanner(blockedBanner);
        }
    }
}

window.wkOnReady(window.initNotificationPermissionBanner);
