/**
 * Task detail page interactions that genuinely require JavaScript:
 * drag-and-drop reordering/nesting of subtasks and retargeting of the shared
 * add/edit subtask modal. Everything else (voting, coordination, helper
 * approval, toggling, deleting) is plain boosted POST forms re-rendered
 * server-side.
 */
(function () {
  'use strict';

  function refreshCurrentPage() {
    if (typeof window.wkNavigate === 'function') window.wkNavigate(window.location.href);
    else window.location.reload();
  }

  // ─── Shared add/edit modal retargeting ──────────────────────────────────
  // One modal serves both the add button and every per-subtask edit button;
  // the clicked button carries the target URL and current title.
  function handleSubtaskEdit(e) {
    var editButton = e.target.closest && e.target.closest('[data-subtask-edit]');
    var addButton = e.target.closest && e.target.closest('[data-subtask-add]');
    if (!editButton && !addButton) return;

    var form = document.getElementById('editSubtaskForm');
    var title = document.getElementById('editSubtaskTitle');
    var modalTitle = document.getElementById('editSubtaskModalLabel');
    var submitLabel = document.querySelector('[data-subtask-save-label]');
    var submitIcon = document.querySelector('[data-subtask-save-icon]');
    if (!form || !title || !modalTitle || !submitLabel || !submitIcon) return;

    var modal = document.getElementById('editSubtaskModal');
    var i18n = modal ? modal.dataset : {};
    if (editButton) {
      form.action = editButton.dataset.editUrl;
      title.value = editButton.dataset.subtaskTitle || '';
      modalTitle.textContent = i18n.editTitle || '';
      submitLabel.textContent = i18n.saveLabel || '';
      submitIcon.className = 'fas fa-floppy-disk fa-fw';
    } else {
      form.action = addButton.dataset.addUrl;
      title.value = '';
      modalTitle.textContent = i18n.addTitle || '';
      submitLabel.textContent = i18n.addLabel || '';
      submitIcon.className = 'fas fa-plus fa-fw';
    }
  }

  // The script tag lives inside the swapped <body>, so it re-executes on every
  // visit; the delegated document listener must be registered only once.
  if (!window.wkTasksDetailHandlersRegistered) {
    window.wkTasksDetailHandlersRegistered = true;
    document.addEventListener('click', handleSubtaskEdit, true);
  }

  // ─── Subtask drag-and-drop sorting and nesting ──────────────────────────
  function serializeSubtaskTree() {
    var items = [];
    document.querySelectorAll('[data-subtask-sort-list]').forEach(function (list) {
      var parentId = list.dataset.parentId ? parseInt(list.dataset.parentId, 10) : null;
      Array.from(list.children).filter(function (item) { return item.dataset.id; }).forEach(function (item, order) {
        item.dataset.parentId = parentId === null ? '' : String(parentId);
        items.push({ id: parseInt(item.dataset.id, 10), parent_id: parentId, order: order });
      });
    });
    return items;
  }

  function initSubtaskSorting() {
    var lists = Array.from(document.querySelectorAll('[data-subtask-sort-list]'));
    var detail = document.querySelector('[data-task-detail]');
    var reorderUrl = detail && detail.dataset.subtaskReorderUrl;
    var taskId = detail && detail.dataset.taskId;
    if (!lists.length || !reorderUrl || typeof window.initSortableList !== 'function') return;

    var expandedParent = null;
    var expandedParentPaddingClass = 'tw-pb-[var(--subtask-drag-space)]';

    function canNestIn(targetList, dragEl) {
      if (!targetList.dataset.parentId) return false;
      var parentItem = targetList.closest('li[data-id]');
      if (!parentItem || parentItem.dataset.parentId || parentItem === dragEl) return false;

      var childList = Array.from(dragEl.children).find(function (el) { return el.matches('[data-subtask-sort-list]'); });
      return !childList || !Array.from(childList.children).some(function (child) { return child.dataset.id; });
    }

    function getNestingTargetList(event) {
      if (event.to && event.to.dataset.parentId) return event.to;

      var related = event.related;
      if (!related || typeof related.closest !== 'function') return null;
      var relatedList = related.closest('[data-subtask-drop-target]');
      if (relatedList) return relatedList;

      var parentItem = related.closest('li[data-id]');
      if (!parentItem || parentItem.dataset.parentId) return null;
      return Array.from(parentItem.children).find(function (el) { return el.matches('[data-subtask-drop-target]'); });
    }

    function clearExpandedParent() {
      if (!expandedParent) return;
      expandedParent.classList.remove(expandedParentPaddingClass);
      expandedParent.style.removeProperty('--subtask-drag-space');
      expandedParent = null;
    }

    function updateExpandedParent(event) {
      var targetList = event && getNestingTargetList(event);
      var dragEl = event && event.dragged;
      var nextParent = targetList && dragEl && canNestIn(targetList, dragEl)
        ? targetList.closest('li[data-id]')
        : null;

      if (expandedParent === nextParent) return;
      clearExpandedParent();
      if (!nextParent) return;

      var basePadding = parseFloat(window.getComputedStyle(nextParent).paddingBottom) || 0;
      var reservedSpace = basePadding + dragEl.offsetHeight;
      nextParent.style.setProperty('--subtask-drag-space', reservedSpace + 'px');
      nextParent.classList.add(expandedParentPaddingClass);
      expandedParent = nextParent;
    }

    function updateNestedDropTargets(dragEl, isDragging) {
      var draggedItemHasChildren = dragEl && Array.from(dragEl.children).some(function (el) {
        return el.matches('[data-subtask-sort-list]') &&
          Array.from(el.children).some(function (child) { return child.dataset.id; });
      });

      document.querySelectorAll('[data-subtask-drop-target]').forEach(function (target) {
        var parentItem = target.closest('li[data-id]');
        var isEmpty = !Array.from(target.children).some(function (child) { return child.dataset.id; });
        var canNest = isDragging && !draggedItemHasChildren && parentItem !== dragEl;

        if (canNest) {
          target.classList.remove('tw-hidden');
          target.classList.add('tw-border-2', 'tw-border-dashed', 'tw-border-subtle', 'tw-rounded', 'tw-max-h-[var(--subtask-drop-target-height)]');
          target.style.setProperty('--subtask-drop-target-height', target.offsetHeight + 'px');
        } else {
          target.classList.remove('tw-border-2', 'tw-border-dashed', 'tw-border-subtle', 'tw-rounded', 'tw-max-h-[var(--subtask-drop-target-height)]');
          target.style.removeProperty('--subtask-drop-target-height');
          if (isEmpty) target.classList.add('tw-hidden');
        }
      });
    }

    lists.forEach(function (list) {
      window.initSortableList(list, {
        reorderUrl: reorderUrl,
        handle: '[data-subtask-handle]',
        forceFallback: true,
        group: {
          name: 'task-subtasks-' + taskId,
          pull: true,
          put: function (to, from, dragEl) {
            if (!to.el.dataset.parentId) return true;
            return canNestIn(to.el, dragEl);
          },
        },
        serialize: serializeSubtaskTree,
        onStart: function (event) { updateNestedDropTargets(event.item, true); },
        onMove: updateExpandedParent,
        onEnd: function () {
          updateNestedDropTargets(null, false);
          clearExpandedParent();
        },
        onSaved: refreshCurrentPage,
        onError: refreshCurrentPage,
      });
    });
  }

  window.wkOnReady(function () {
    initSubtaskSorting();
  });
}());
