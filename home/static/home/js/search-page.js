/* Search page chip-filter initialization. */
(function () {
  function initSearchPage() {
    window.initChipFilters({
      formId: 'search-form',
      storageKey: window.WK_SEARCH_KEYS.CATS,
      queryInputId: 'sq',
      submitOnlyWithQuery: true
    });
  }

  window.wkOnPageContent(initSearchPage);
})();
