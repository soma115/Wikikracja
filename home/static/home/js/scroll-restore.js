// Przywraca pozycję scrolla po przeładowaniu strony wywołanym przez form submit.
// Użycie: dodaj data-preserve-scroll do <form>.
// Dodatkowo: auto-ukrywa toast messages po 4 sekundach.
window.wkOnReady(function () {
  document.querySelectorAll('#django-toasts .tw-toast-msg:not(.tw-toast-persist)').forEach(function (el) {
    setTimeout(function () {
      el.classList.add('tw-toast-msg--out');
      setTimeout(function () { el.remove(); }, 400);
    }, 4000);
  });
});
(function () {
  function key() {
    return 'scroll_restore:' + location.pathname;
  }

  function restore() {
    var saved = sessionStorage.getItem(key());
    if (saved !== null) {
      sessionStorage.removeItem(key());
      window.scrollTo({ top: parseInt(saved, 10), left: 0, behavior: 'instant' });
    }
  }

  // Restore po pełnym przeładowaniu — layout musi być stabilny zanim scrollujemy.
  window.addEventListener('load', restore);

  // Delegated zapis — nie wymaga wiązania per formularz, więc działa też dla
  // elementów doprowadzonych późniejszymi podmianami <body> przez HTMX.
  document.addEventListener('submit', function (e) {
    if (e.target.matches && e.target.matches('form[data-preserve-scroll]')) {
      sessionStorage.setItem(key(), window.scrollY);
    }
  });

  // Po podmianie <body> przez HTMX nie ma zdarzenia load. HTMX przewija stronę
  // do góry synchronicznie po settle, więc restore musi być odroczony o tick.
  document.addEventListener('htmx:afterSettle', function (event) {
    if (event.detail.target !== document.body) return;
    if (sessionStorage.getItem(key()) === null) return;
    setTimeout(restore, 0);
  });
})();
