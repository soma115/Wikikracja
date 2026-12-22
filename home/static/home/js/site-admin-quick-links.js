/* Group settings quick-link editing and drag-and-drop ordering. */
(function () {
  var draggedItem = null;

  function formElements() {
    return {
      titleInput: document.getElementById('quick_link_title'),
      urlInput: document.getElementById('quick_link_url'),
      action: document.getElementById('form-action'),
      formTitle: document.getElementById('form-title'),
      submitButton: document.getElementById('submit-btn'),
      cancelButton: document.getElementById('cancel-edit-btn'),
      form: document.getElementById('tw-quick-link-form'),
    };
  }

  function setSubmitButton(button, iconClass, label) {
    button.innerHTML = '<i class="fas ' + iconClass + ' fa-fw tw-me-1"></i>' + label;
  }

  // Edit functionality
  function startEdit(button) {
    var elements = formElements();
    if (!elements.form) return;
    elements.titleInput.value = button.dataset.title;
    elements.urlInput.value = button.dataset.url;
    elements.action.name = 'edit_quick_link';
    elements.action.value = button.dataset.linkId;
    elements.formTitle.textContent = elements.form.dataset.editTitle || '';
    setSubmitButton(elements.submitButton, 'fa-check', elements.form.dataset.saveLabel || '');
    elements.cancelButton.classList.remove('tw-d-none');
  }

  function cancelEdit() {
    var elements = formElements();
    if (!elements.form) return;
    elements.titleInput.value = '';
    elements.urlInput.value = '';
    elements.action.name = 'save_quick_link';
    elements.action.value = '1';
    elements.formTitle.textContent = elements.form.dataset.addTitle || '';
    setSubmitButton(elements.submitButton, 'fa-plus', elements.form.dataset.addLabel || '');
    elements.cancelButton.classList.add('tw-d-none');
  }

  document.addEventListener('click', function(event) {
    var editButton = event.target.closest ? event.target.closest('.tw-quick-link-edit') : null;
    if (editButton) {
      startEdit(editButton);
      return;
    }
    var cancelButton = event.target.closest ? event.target.closest('#cancel-edit-btn') : null;
    if (cancelButton) cancelEdit();
  });

  // Drag and drop reordering
  document.addEventListener('dragstart', function(event) {
    var item = event.target.closest ? event.target.closest('.tw-quick-link-item') : null;
    if (!item || !item.closest('#quick-links-list')) return;
    draggedItem = item;
    item.classList.add('tw-dragging');
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
  });

  document.addEventListener('dragend', function(event) {
    var item = event.target.closest ? event.target.closest('.tw-quick-link-item') : null;
    if (!item || !item.closest('#quick-links-list')) return;
    item.classList.remove('tw-dragging');
    draggedItem = null;
    saveOrder(item.closest('#quick-links-list'));
  });

  document.addEventListener('dragover', function(event) {
    var list = event.target.closest ? event.target.closest('#quick-links-list') : null;
    if (!list || !draggedItem) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
    var target = event.target.closest('.tw-quick-link-item');
    if (target && target !== draggedItem) {
      var rect = target.getBoundingClientRect();
      var midY = rect.top + rect.height / 2;
      if (event.clientY < midY) {
        list.insertBefore(draggedItem, target);
      } else {
        list.insertBefore(draggedItem, target.nextSibling);
      }
    }
  });

  function saveOrder(list) {
    if (!list || !list.dataset.reorderUrl) return;
    var items = list.querySelectorAll('.tw-quick-link-item');
    var orderData = [];
    items.forEach(function(item) {
      orderData.push(item.dataset.linkId);
    });

    // Send order to server
    fetch(list.dataset.reorderUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
        'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value
      },
      body: 'reorder_quick_links=1&order=' + JSON.stringify(orderData)
    }).then(function(r) { return r.json(); }).then(function(data) {
      if (!data.ok) return;
    }).catch(function(err) {
      console.error('Error saving order:', err);
    });
  }
})();
