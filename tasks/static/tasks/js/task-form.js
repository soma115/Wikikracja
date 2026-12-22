/* Task form popover initialization. */
(function () {
  function initTaskFormPopovers() {
    if (!window.TwPopover) return;
    document.querySelectorAll('[data-tw-toggle="popover"]').forEach(function (el) {
      window.TwPopover.getOrCreateInstance(el);
    });
  }

  window.wkOnPageContent(initTaskFormPopovers);
})();
