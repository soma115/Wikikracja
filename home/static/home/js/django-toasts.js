(function() {
  var toasts = document.getElementById('django-toasts');

  // Wyśrodkuj względem karty i dopiero wtedy pokaż toast (startuje ukryty w CSS).
  function place() {
    var card = document.querySelector('main .tw-card');
    if (card) {
      var r = card.getBoundingClientRect();
      toasts.style.left = (r.left + r.width / 2) + 'px';
    }
    toasts.classList.add('tw-visible');
  }

  // Jedyne co przesuwa kartę po załadowaniu to animacja banera powiadomień
  // (max-height .3s rozpycha <main> w dół). Jeśli baner właśnie się rozwija,
  // czekamy na koniec animacji — toast pojawi się od razu we właściwym miejscu,
  // bez przeskoku. Bez banera pozycjonujemy natychmiast. setTimeout to bezpiecznik,
  // gdyby transitionend nie wystartował (np. baner nie zmienił wysokości).
  window.wkOnReady(function() {
    var expanding = null;
    document.querySelectorAll('.tw-notif-banner-wrap').forEach(function(w) {
      var mh = w.style.maxHeight;
      if (mh && mh !== '0px' && mh !== '0') expanding = w;
    });
    if (expanding) {
      expanding.addEventListener('transitionend', place, { once: true });
      setTimeout(place, 500);
    } else {
      place();
    }
  });
})();
