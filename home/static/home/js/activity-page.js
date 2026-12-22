/* Activity page actions and chip-filter initialization. */
(function () {
  document.addEventListener('click', function(event) {
    var button = event.target.closest ? event.target.closest('#tw-btn-mark-all') : null;
    if (!button) return;
    var scope = button.closest('[data-mark-all-read-url]');
    var url = scope && scope.dataset.markAllReadUrl;
    if (!url) return;
    window.apiFetch(url + window.location.search, { method: 'POST' }).then(function(r) { return r.json(); }).then(function(data) {
      if (data.success) location.reload();
    });
  });

  function initActivityPage() {
    window.initChipFilters({
      formId: 'activity-filter-form',
      storageKey: window.WK_SEARCH_KEYS.ACTIVITY_TYPES
    });
  }

  window.wkOnPageContent(initActivityPage);
})();
