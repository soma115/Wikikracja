/**
 * Dashboard page behavior: featured carousel, mini calendar navigation,
 * task-link preferences and sortable tile layout. Loaded as an ES module, so
 * all scans are idempotent and delegated listeners are registered only once.
 */
(function () {
  var activeCarousel = null;

  function stopActiveCarousel() {
    if (activeCarousel) activeCarousel.stop();
    activeCarousel = null;
  }

  function initFeaturedCarousel() {
    var carousel = document.getElementById('featured-docs-carousel');
    if (!carousel || !carousel.isConnected) {
      stopActiveCarousel();
      return;
    }
    if (activeCarousel && activeCarousel.element === carousel) return;
    stopActiveCarousel();

    var track = carousel.querySelector('.tw-featured-carousel-track');
    var items = carousel.querySelectorAll('.tw-featured-carousel-item');
    var prev = carousel.querySelector('[data-carousel-prev]');
    var next = carousel.querySelector('[data-carousel-next]');
    if (!track || items.length < 2) {
      if (prev) prev.classList.add('tw-d-none');
      if (next) next.classList.add('tw-d-none');
      return;
    }
    var index = 0;
    var timer = null;
    function go(i) {
      index = (i + items.length) % items.length;
      track.style.transform = 'translateX(' + (-index * 100) + '%)';
    }
    function start() { timer = setInterval(function () { go(index + 1); }, 6000); }
    function stop() { if (timer) { clearInterval(timer); timer = null; } }
    function restart() { stop(); start(); }
    if (prev) prev.addEventListener('click', function () { go(index - 1); restart(); });
    if (next) next.addEventListener('click', function () { go(index + 1); restart(); });
    carousel.addEventListener('mouseenter', stop);
    carousel.addEventListener('mouseleave', start);
    start();
    activeCarousel = { element: carousel, stop: stop };
  }

  function loadCalendarMonth(calendarEl, month) {
    var calendarUrl = calendarEl.dataset.calendarUrl;
    if (!calendarUrl) return;
    fetch(calendarUrl + (month ? '?month=' + month : ''), {headers: {'X-Requested-With': 'XMLHttpRequest'}})
      .then(function(r){ return r.text(); })
      .then(function(html){
        calendarEl.innerHTML = html;
        history.replaceState(null, '', (month ? '?month=' + month : window.location.pathname) + '#calendar');
      });
  }

  document.addEventListener('click', function(e) {
    var btn = e.target.closest ? e.target.closest('.tw-cal-nav') : null;
    if (!btn) return;
    var calendarEl = btn.closest('#calendar');
    if (!calendarEl) return;
    e.preventDefault();
    loadCalendarMonth(calendarEl, btn.dataset.month);
  });

  // Zachowaj kategorie/sortowanie z zadań przy kliku "Wszystkie moje zadania"
  function initMyTasksLink() {
    if (!window.PagePrefs || typeof window.PagePrefs.read !== 'function') return;
    var data = window.PagePrefs.read('tasks');
    if (!data) return;
    var link = document.getElementById('dash-my-tasks');
    if (!link) return;
    var savedUrl = data.lastUrl;
    if (!savedUrl) return;
    var savedLocation;
    try {
      savedLocation = new URL(savedUrl, window.location.href);
    } catch (e) {
      return;
    }
    if (savedLocation.origin !== window.location.origin || savedLocation.pathname.split('/')[1] !== 'tasks') return;
    var saved = savedLocation.searchParams;
    var url = new URL(link.href, window.location.href);
    saved.forEach(function(value, key) {
      if (key === 'tab') return;
      if (!url.searchParams.has(key)) url.searchParams.append(key, value);
    });
    link.href = url.pathname + url.search;
  }

  function initDashboardSorting() {
    var grid = document.getElementById('dashboard-grid');
    if (!grid || grid.dataset.sortableGridInitialized === 'true' || typeof window.initSortableGrid !== 'function') return;
    grid.dataset.sortableGridInitialized = 'true';
    window.initSortableGrid(grid, {
      storageKey: grid.dataset.layoutStorageKey || 'dashboardLayout'
    });
  }

  function initDashboardPage() {
    initFeaturedCarousel();
    initMyTasksLink();
    initDashboardSorting();
  }

  window.wkOnPageContent(initDashboardPage);
})();
