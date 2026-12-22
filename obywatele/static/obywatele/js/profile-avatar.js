/* Avatar click-to-upload + preview + auto-submit (hover overlay is CSS-only). */
(function () {
  document.addEventListener('click', function (event) {
    const wrap = event.target.closest ? event.target.closest('#avatar-wrap') : null;
    if (!wrap) return;
    const input = document.getElementById('avatar-input');
    if (input) input.click();
  });

  document.addEventListener('change', function (event) {
    const input = event.target;
    if (!input || input.id !== 'avatar-input') return;
    const form = document.getElementById('avatar-form');
    if (!input.files || !input.files[0] || !form) return;
    const reader = new FileReader();
    reader.onload = function(e) {
      const existing = document.getElementById('avatar-img');
      if (!existing) return;
      if (existing.tagName === 'IMG') {
        existing.src = e.target.result;
      } else {
        const img = document.createElement('img');
        img.id = 'avatar-img';
        img.src = e.target.result;
        img.alt = 'avatar';
        img.className = 'tw-avatar tw-avatar-7xl tw-avatar-bordered';
        existing.replaceWith(img);
      }
    };
    reader.readAsDataURL(input.files[0]);
    form.submit();
  });
})();
