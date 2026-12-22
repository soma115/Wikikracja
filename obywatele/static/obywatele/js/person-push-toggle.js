/* Per-person push notification toggle on the citizen detail page. */
(function () {
  document.addEventListener('change', function (event) {
    const toggle = event.target;
    if (!toggle || toggle.id !== 'toggle-person-push') return;
    const previous = !toggle.checked;
    window.apiFetch(toggle.dataset.url, { method: 'POST', body: { enabled: toggle.checked } })
      .then(response => response.json())
      .then(data => { if (!data.success) toggle.checked = previous; })
      .catch(() => { toggle.checked = previous; });
  });
})();
