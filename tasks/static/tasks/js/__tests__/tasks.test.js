/**
 * @jest-environment jsdom
 */
const fs = require('fs');
const path = require('path');

const TASKS_JS_PATH = path.join(__dirname, '..', 'tasks.js');
let readyCallback;

function loadTasksScript() {
  const source = fs.readFileSync(TASKS_JS_PATH, 'utf8');
  new Function(source)();
}

function buildModal() {
  document.body.innerHTML = `
    <button type="button" data-subtask-add data-add-url="/tasks/1/subtasks/add/">Add</button>
    <button type="button" data-subtask-edit data-edit-url="/tasks/1/subtasks/7/edit/" data-subtask-title="Existing title">Edit</button>
    <div id="editSubtaskModal" data-add-title="Add a task" data-edit-title="Edit task" data-add-label="Add" data-save-label="Save">
      <form id="editSubtaskForm" method="post" action="/tasks/1/subtasks/add/">
        <h5 id="editSubtaskModalLabel"></h5>
        <input id="editSubtaskTitle" name="title">
        <button type="submit"><i data-subtask-save-icon class="fas fa-plus fa-fw"></i> <span data-subtask-save-label></span></button>
      </form>
    </div>`;
}

function insertTaskDetailConfig(reorderUrl = '/tasks/1/subtasks/reorder/') {
  document.body.insertAdjacentHTML('afterbegin', `<div data-task-detail data-task-id="1" data-subtask-reorder-url="${reorderUrl}"></div>`);
}

describe('task detail interactions', () => {
  beforeAll(() => {
    window.wkOnReady = (callback) => { readyCallback = callback; };
    window.initSortableList = jest.fn();
    loadTasksScript();
  });

  beforeEach(() => {
    document.body.innerHTML = '';
    window.initSortableList.mockClear();
  });

  test('clicking the add button retargets the shared modal to the add endpoint', () => {
    buildModal();
    document.querySelector('[data-subtask-add]').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));

    expect(document.getElementById('editSubtaskForm').action).toBe('http://localhost/tasks/1/subtasks/add/');
    expect(document.getElementById('editSubtaskTitle').value).toBe('');
    expect(document.getElementById('editSubtaskModalLabel').textContent).toBe('Add a task');
    expect(document.querySelector('[data-subtask-save-label]').textContent).toBe('Add');
    expect(document.querySelector('[data-subtask-save-icon]').className).toBe('fas fa-plus fa-fw');
  });

  test('clicking an edit button retargets the shared modal to the edit endpoint with the current title', () => {
    buildModal();
    document.querySelector('[data-subtask-edit]').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));

    expect(document.getElementById('editSubtaskForm').action).toBe('http://localhost/tasks/1/subtasks/7/edit/');
    expect(document.getElementById('editSubtaskTitle').value).toBe('Existing title');
    expect(document.getElementById('editSubtaskModalLabel').textContent).toBe('Edit task');
    expect(document.querySelector('[data-subtask-save-label]').textContent).toBe('Save');
    expect(document.querySelector('[data-subtask-save-icon]').className).toBe('fas fa-floppy-disk fa-fw');
  });

  test('clicks outside subtask buttons leave the modal untouched', () => {
    buildModal();
    document.body.insertAdjacentHTML('beforeend', '<button type="button" id="unrelated">Other</button>');
    document.getElementById('unrelated').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));

    expect(document.getElementById('editSubtaskModalLabel').textContent).toBe('');
  });

  test('initializes drag-and-drop sorting for every subtask list', () => {
    document.body.innerHTML = `
      <ul data-subtask-sort-list data-parent-id=""><li data-id="1">A</li></ul>
      <ul data-subtask-sort-list data-parent-id="1"><li data-id="2">B</li></ul>`;
    insertTaskDetailConfig();
    readyCallback();

    expect(window.initSortableList).toHaveBeenCalledTimes(2);
    const [list, config] = window.initSortableList.mock.calls[0];
    expect(list.dataset.subtaskSortList).toBeDefined();
    expect(config.reorderUrl).toBe('/tasks/1/subtasks/reorder/');
    expect(config.handle).toBe('[data-subtask-handle]');
    expect(config.group.name).toBe('task-subtasks-1');
  });

  test('serialize builds the nested id/parent/order payload from the DOM tree', () => {
    document.body.innerHTML = `
      <ul data-subtask-sort-list data-parent-id="">
        <li data-id="1" data-parent-id="">
          <ul data-subtask-sort-list data-parent-id="1">
            <li data-id="3" data-parent-id="1"></li>
            <li data-id="4" data-parent-id="1"></li>
          </ul>
        </li>
        <li data-id="2" data-parent-id=""></li>
      </ul>`;
    insertTaskDetailConfig();
    readyCallback();

    const [, config] = window.initSortableList.mock.calls[0];
    expect(config.serialize()).toEqual([
      { id: 1, parent_id: null, order: 0 },
      { id: 2, parent_id: null, order: 1 },
      { id: 3, parent_id: 1, order: 0 },
      { id: 4, parent_id: 1, order: 1 },
    ]);
  });

  test('group put allows the root list but gates nesting by depth and children', () => {
    document.body.innerHTML = `
      <ul data-subtask-sort-list data-parent-id="">
        <li data-id="1" data-parent-id="">
          <ul data-subtask-sort-list data-parent-id="1" data-subtask-drop-target></ul>
        </li>
        <li data-id="2" data-parent-id="">
          <ul data-subtask-sort-list data-parent-id="2" data-subtask-drop-target>
            <li data-id="5" data-parent-id="2"></li>
          </ul>
        </li>
        <li data-id="9" data-parent-id="">
          <ul data-subtask-sort-list data-parent-id="9" data-subtask-drop-target></ul>
        </li>
      </ul>`;
    insertTaskDetailConfig();
    readyCallback();

    const [, config] = window.initSortableList.mock.calls[0];
    const rootList = document.querySelector('ul[data-parent-id=""]');
    const nestedList = document.querySelector('ul[data-parent-id="1"]');
    const childlessItem = document.querySelector('li[data-id="9"]');
    const itemWithChildren = document.querySelector('li[data-id="2"]');

    const toRoot = { el: rootList };
    expect(config.group.put(toRoot, null, childlessItem)).toBe(true);

    const toNested = { el: nestedList };
    // A childless item may be nested in the drop target of a root item.
    expect(config.group.put(toNested, null, childlessItem)).toBe(true);
    // An item that already has children cannot be nested.
    expect(config.group.put(toNested, null, itemWithChildren)).toBe(false);
    // An item cannot be nested into its own child list.
    const parentOfNestedList = nestedList.closest('li[data-id]');
    expect(config.group.put(toNested, null, parentOfNestedList)).toBe(false);
  });

  test('refresh after save navigates through wkNavigate when available', () => {
    document.body.innerHTML = '<ul data-subtask-sort-list data-parent-id=""><li data-id="1">A</li></ul>';
    insertTaskDetailConfig();
    window.wkNavigate = jest.fn();
    readyCallback();

    const [, config] = window.initSortableList.mock.calls[0];
    config.onSaved();
    expect(window.wkNavigate).toHaveBeenCalledWith(window.location.href);

    config.onError();
    expect(window.wkNavigate).toHaveBeenCalledTimes(2);
    delete window.wkNavigate;
  });

  test('does not initialize sorting without a reorder url', () => {
    document.body.innerHTML = '<ul data-subtask-sort-list data-parent-id=""><li data-id="1">A</li></ul>';
    insertTaskDetailConfig('');
    readyCallback();

    expect(window.initSortableList).not.toHaveBeenCalled();
  });
});
