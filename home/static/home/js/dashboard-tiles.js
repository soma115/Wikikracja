(function () {
    'use strict';

    // Dashboard tile visibility: bottom bar with a panel listing all tiles.
    // Hidden state is persisted server-side via window.apiFetch.
    window.wkOnReady(function () {
        var bar = document.getElementById('dashboard-tiles-bar');
        var grid = document.getElementById('dashboard-grid');
        var toggle = document.getElementById('dashboard-tiles-toggle');
        var panel = document.getElementById('dashboard-tiles-panel');
        var countBadge = document.getElementById('dashboard-tiles-hidden-count');
        if (!bar || !grid || !toggle || !panel) return;

        var saveUrl = bar.dataset.saveUrl;
        var labelShow = bar.dataset.labelShow || 'Show tile';
        var labelHide = bar.dataset.labelHide || 'Hide tile';

        var rows = new Map();

        function tileElements() {
            return Array.from(grid.querySelectorAll('.tw-dashboard-tile[data-tile-id]'));
        }

        function isHidden(tile) {
            return tile.classList.contains('tw-d-none');
        }

        function hiddenIds() {
            return tileElements().filter(isHidden).map(function (tile) {
                return tile.dataset.tileId;
            });
        }

        function tileTitle(tile) {
            var heading = tile.querySelector('.tw-tile-heading');
            return heading ? heading.textContent.trim() : tile.dataset.tileId;
        }

        function updateBadge() {
            var count = hiddenIds().length;
            countBadge.textContent = String(count);
            countBadge.classList.toggle('tw-d-none', count === 0);
        }

        function setTileHidden(tile, hidden) {
            tile.classList.toggle('tw-d-none', hidden);
            var row = rows.get(tile.dataset.tileId);
            if (row) {
                row.button.classList.toggle('tw-dashboard-tile-item--hidden', hidden);
                row.icon.classList.toggle('fa-eye', !hidden);
                row.icon.classList.toggle('fa-eye-slash', hidden);
                row.button.setAttribute('aria-label', (hidden ? labelShow : labelHide) + ': ' + row.title);
                row.button.title = row.title;
            }
            updateBadge();
        }

        function buildPanel() {
            tileElements().forEach(function (tile) {
                var id = tile.dataset.tileId;
                var title = tileTitle(tile);
                var hidden = isHidden(tile);

                var button = document.createElement('button');
                button.type = 'button';
                button.className = 'tw-dashboard-tile-item' + (hidden ? ' tw-dashboard-tile-item--hidden' : '');
                button.dataset.tileRef = id;
                button.title = title;
                button.setAttribute('aria-label', (hidden ? labelShow : labelHide) + ': ' + title);

                var icon = document.createElement('i');
                icon.className = 'fas tw-dashboard-tile-item-icon ' + (hidden ? 'fa-eye-slash' : 'fa-eye');
                icon.setAttribute('aria-hidden', 'true');

                var name = document.createElement('span');
                name.className = 'tw-dashboard-tile-item-name';
                name.textContent = title;

                button.appendChild(icon);
                button.appendChild(name);
                panel.appendChild(button);

                rows.set(id, {button: button, icon: icon, title: title});

                button.addEventListener('click', function () {
                    var target = tileElements().filter(function (t) {
                        return t.dataset.tileId === id;
                    })[0];
                    if (!target) return;
                    var wasHidden = isHidden(target);
                    setTileHidden(target, !wasHidden);
                    window.apiFetch(saveUrl, {
                        method: 'POST',
                        body: {hidden: hiddenIds()},
                    }).then(function (response) {
                        return response.json().then(function (data) {
                            return {ok: response.ok, data: data};
                        });
                    }).then(function (result) {
                        if (!result.ok || !result.data.success) {
                            setTileHidden(target, wasHidden);
                            if (window.showToast) window.showToast('Error');
                        }
                    }).catch(function () {
                        setTileHidden(target, wasHidden);
                        if (window.showToast) window.showToast('Error');
                    });
                });
            });
        }

        function fitPanel() {
            // The panel opens downward from the header; cap its height to the
            // viewport space below the toggle so it never leaves the screen.
            var rect = toggle.getBoundingClientRect();
            var below = window.innerHeight - (rect.bottom || rect.top) - 16;
            panel.style.maxHeight = Math.max(140, below) + 'px';
        }

        function setPanelOpen(open) {
            if (open) fitPanel();
            panel.classList.toggle('tw-d-none', !open);
            toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        }

        buildPanel();
        updateBadge();

        toggle.addEventListener('click', function (event) {
            event.stopPropagation();
            setPanelOpen(panel.classList.contains('tw-d-none'));
        });

        document.addEventListener('click', function (event) {
            if (!panel.classList.contains('tw-d-none') && !bar.contains(event.target)) {
                setPanelOpen(false);
            }
        });

        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape') setPanelOpen(false);
        });
    });
}());
