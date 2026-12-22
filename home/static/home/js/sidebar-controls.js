window.initSidebarControls = function() {
    const sidebar = document.getElementById('sidebar');
    const toggle = document.getElementById('sidebar-toggle');
    const overlay = document.getElementById('sidebar-overlay');
    const closeBtn = document.getElementById('sidebar-close-btn');
    const mainArea = document.querySelector('.tw-main-area');
    const collapseButton = document.getElementById('sidebar-collapse-btn');
    const collapseIcon = document.getElementById('sidebar-collapse-icon');
    if (!sidebar) return;

    function setSidebarOpen(open) {
        sidebar.classList.toggle('tw-sidebar-open', open);
        if (overlay) overlay.classList.toggle('tw-d-none', !open);
    }

    if (toggle && toggle.dataset.sidebarToggleInitialized !== 'true') {
        toggle.dataset.sidebarToggleInitialized = 'true';
        toggle.addEventListener('click', function() {
            setSidebarOpen(!sidebar.classList.contains('tw-sidebar-open'));
        });
    }
    if (closeBtn && closeBtn.dataset.sidebarToggleInitialized !== 'true') {
        closeBtn.dataset.sidebarToggleInitialized = 'true';
        closeBtn.addEventListener('click', function() { setSidebarOpen(false); });
    }
    if (overlay && overlay.dataset.sidebarToggleInitialized !== 'true') {
        overlay.dataset.sidebarToggleInitialized = 'true';
        overlay.addEventListener('click', function() { setSidebarOpen(false); });
    }

    const STORAGE_KEY = 'sidebar_collapsed';
    function applyState(collapsed) {
        if (collapsed) {
            sidebar.classList.add('tw-collapsed');
            mainArea?.classList.add('tw-sidebar-collapsed');
            collapseIcon?.classList.replace('fa-angles-left', 'fa-angles-right');
        } else {
            sidebar.classList.remove('tw-collapsed');
            mainArea?.classList.remove('tw-sidebar-collapsed');
            collapseIcon?.classList.replace('fa-angles-right', 'fa-angles-left');
        }
    }
    applyState(localStorage.getItem(STORAGE_KEY) === 'true');
    if (collapseButton && collapseButton.dataset.sidebarCollapseInitialized !== 'true') {
        collapseButton.dataset.sidebarCollapseInitialized = 'true';
        collapseButton.addEventListener('click', function() {
            const isCollapsed = sidebar.classList.contains('tw-collapsed');
            applyState(!isCollapsed);
            localStorage.setItem(STORAGE_KEY, String(!isCollapsed));
        });
    }

    if (!window.wkSidebarTouchHandlersInitialized) {
        window.wkSidebarTouchHandlersInitialized = true;
        const MIN_DX = 60;
        let startX = 0;
        let startY = 0;
        let tracking = false;
        document.addEventListener('touchstart', function(event) {
            const currentSidebar = document.getElementById('sidebar');
            if (!currentSidebar || !window.wkMobileMedia?.matches || event.touches.length !== 1) return;
            if (event.target.closest('input, textarea, select, [contenteditable]')) return;
            if (!currentSidebar.classList.contains('tw-sidebar-open') || !currentSidebar.contains(event.target)) return;
            tracking = true;
            startX = event.touches[0].clientX;
            startY = event.touches[0].clientY;
        }, {passive: true});
        document.addEventListener('touchend', function(event) {
            if (!tracking) return;
            tracking = false;
            const dx = event.changedTouches[0].clientX - startX;
            const dy = event.changedTouches[0].clientY - startY;
            if (Math.abs(dy) <= Math.abs(dx) && dx <= -MIN_DX) {
                document.getElementById('sidebar')?.classList.remove('tw-sidebar-open');
                document.getElementById('sidebar-overlay')?.classList.add('tw-d-none');
            }
        }, {passive: true});
    }
};
window.wkOnReady(window.initSidebarControls);
document.addEventListener('wk:page-content-loaded', function() {
    window.initSidebarControls();
});
