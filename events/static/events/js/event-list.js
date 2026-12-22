/* Events list: day-click filter/highlight/hash handling and year auto-submit. */
(function () {
  function dayUrl(iso) {
    return window.location.pathname + '?month=' + iso.slice(0, 7) + '#day-' + iso;
  }

  function highlightSelectedDay(iso) {
    document.querySelectorAll('.tw-cal-day-link.tw-cal-day-link--selected').forEach(function(el){
      el.classList.remove('tw-cal-day-link--selected');
    });
    document.querySelectorAll('[data-day="' + iso + '"]').forEach(function(el){
      el.classList.add('tw-cal-day-link--selected');
    });
  }

  function updateEmptyState() {
    var emptyEl = document.querySelector('.tw-events-empty');
    if (emptyEl) emptyEl.classList.toggle('tw-d-none', Boolean(document.querySelector('.tw-agenda-day:not(.tw-d-none)')));
  }

  function updateCreateEventLinks(iso) {
    var calendarEl = document.getElementById('events-calendar');
    var createEventPath = calendarEl && calendarEl.dataset.createEventPath;
    if (!createEventPath) return;
    document.querySelectorAll('a[href]').forEach(function(link){
      if (link.pathname !== createEventPath) return;
      var url = new URL(link.href, window.location.href);
      url.searchParams.set('date', iso);
      link.href = url.pathname + url.search + url.hash;
    });
  }

  function setDateFilter(iso) {
    document.querySelectorAll('.tw-agenda-day').forEach(function(day){
      day.classList.toggle('tw-d-none', day.id.replace('day-','') !== iso);
    });
    document.querySelectorAll('[data-view-only="grid"] [data-date]').forEach(function(el){
      el.classList.toggle('tw-d-none', el.dataset.date !== iso);
    });
    updateEmptyState();
  }

  function jumpToDay(iso) {
    updateCreateEventLinks(iso);
    highlightSelectedDay(iso);
    setDateFilter(iso);
    var url = dayUrl(iso);
    if (window.location.pathname + window.location.search + window.location.hash !== url) {
      history.replaceState(null, '', url);
    }
  }

  document.addEventListener('click', function(e){
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    var dayLink = e.target.closest ? e.target.closest('[data-day]') : null;
    if (!dayLink) return;
    var calendarEl = dayLink.closest('#events-calendar');
    if (!calendarEl) return;
    e.preventDefault();
    jumpToDay(dayLink.dataset.day);
  });

  document.addEventListener('change', function(e){
    var yearSelect = e.target && e.target.closest ? e.target.closest('.tw-cal-year-select') : null;
    if (!yearSelect || !yearSelect.closest('#events-calendar') || !yearSelect.form) return;
    if (typeof yearSelect.form.requestSubmit === 'function') yearSelect.form.requestSubmit();
    else yearSelect.form.submit();
  });

  function initEventsList() {
    var calendarEl = document.getElementById('events-calendar');
    if (!calendarEl) return;
    var hash = window.location.hash;
    if (hash.indexOf('#day-') !== 0) return;
    var iso = hash.slice(5);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return;
    if (calendarEl.dataset.month === iso.slice(0, 7)) jumpToDay(iso);
    else window.location.replace(dayUrl(iso));
  }

  window.wkOnPageContent(initEventsList);
})();
