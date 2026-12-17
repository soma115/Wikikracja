/**
 * @jest-environment jsdom
 *
 * Regression tests for the project-owned Tailwind UI components:
 * TwModal, TwDropdown, TwCollapse, TwTab, TwTooltip, TwPopover.
 */

function loadComponents() {
  require('../dom-utils.js');
  require('../tw-collapse.js');
  require('../tw-dropdown.js');
  require('../tw-modal.js');
  require('../tw-popover.js');
  require('../tw-tab.js');
  require('../tw-tooltip.js');
}

describe('Tailwind UI components', () => {
  beforeAll(() => {
    document.body.innerHTML = `
      <!-- collapse -->
      <button type="button" data-tw-toggle="collapse" data-tw-target="#collapse-1" id="collapse-btn">Toggle</button>
      <div class="tw-collapse" id="collapse-1"></div>

      <!-- dropdown -->
      <div class="tw-dropdown" id="test-dropdown">
        <button type="button" data-tw-toggle="dropdown" id="dropdown-btn" aria-expanded="false">Menu</button>
        <ul class="tw-dropdown-menu tw-dropdown-menu-end tw-dropdown-menu--viewport-fit" id="dropdown-menu">
          <li><a class="tw-dropdown-item" href="#">Item</a></li>
        </ul>
      </div>

      <!-- modal -->
      <button type="button" data-tw-toggle="modal" data-tw-target="#test-modal" id="modal-open">Open</button>
      <div class="tw-modal" id="test-modal">
        <div class="tw-modal-dialog">
          <button type="button" data-tw-dismiss="modal" id="modal-close">Close</button>
          <input type="text" />
        </div>
      </div>

      <!-- popover -->
      <button type="button" data-tw-toggle="popover" data-tw-title="Title" data-tw-content="Body" id="popover-btn">Popover</button>

      <!-- tabs -->
      <ul class="tw-nav-tabs" id="tabs">
        <li><a href="#tab-a" data-tw-toggle="tab" class="tw-active" id="tab-a-link">A</a></li>
        <li><a href="#tab-b" data-tw-toggle="tab" id="tab-b-link">B</a></li>
      </ul>
      <div id="tab-a" class="tw-tab-pane tw-show tw-active">A</div>
      <div id="tab-b" class="tw-tab-pane">B</div>

      <!-- tooltip -->
      <button type="button" data-tw-toggle="tooltip" data-tw-title="Tooltip" title="Tooltip" id="tooltip-btn">?</button>
    `;
    loadComponents();
  });

  beforeEach(() => {
    jest.useFakeTimers();

    // Close any open dropdown
    if (window.TwDropdown) window.TwDropdown.closeAll();

    // Close any open modal
    const openModal = document.querySelector('.tw-modal.tw-show');
    if (openModal && window.TwModal) window.TwModal.hide(openModal);

    // Reset collapse
    const collapse = document.getElementById('collapse-1');
    const collapseBtn = document.getElementById('collapse-btn');
    if (collapse) collapse.classList.remove('tw-show');
    if (collapseBtn) collapseBtn.setAttribute('aria-expanded', 'false');

    // Reset dropdown
    const dropdownMenu = document.getElementById('dropdown-menu');
    const dropdownBtn = document.getElementById('dropdown-btn');
    if (dropdownMenu) dropdownMenu.classList.remove('tw-show');
    if (dropdownBtn) dropdownBtn.setAttribute('aria-expanded', 'false');

    // Reset tabs to initial (A active)
    const tabA = document.getElementById('tab-a');
    const tabB = document.getElementById('tab-b');
    const linkA = document.getElementById('tab-a-link');
    const linkB = document.getElementById('tab-b-link');
    if (tabA) tabA.classList.add('tw-show', 'tw-active');
    if (tabA) tabA.setAttribute('aria-hidden', 'false');
    if (tabB) tabB.classList.remove('tw-show', 'tw-active');
    if (tabB) tabB.setAttribute('aria-hidden', 'true');
    if (linkA) {
      linkA.classList.add('tw-active');
      linkA.setAttribute('aria-selected', 'true');
    }
    if (linkB) {
      linkB.classList.remove('tw-active');
      linkB.setAttribute('aria-selected', 'false');
    }

    // Re-initialize popover so its per-element click listener is bound
    const popoverBtn = document.getElementById('popover-btn');
    if (popoverBtn) {
      const existing = window.TwPopover ? window.TwPopover.getInstance(popoverBtn) : null;
      if (existing) existing.dispose();
      if (window.TwPopover) window.TwPopover.getOrCreateInstance(popoverBtn);
    }

    // Remove floating elements and body lock
    document.body.classList.remove('tw-modal-open');
    document.querySelectorAll('.tw-tooltip, .tw-popover, .tw-modal-backdrop').forEach((el) => el.remove());
    document.querySelectorAll('[aria-describedby]').forEach((el) => el.removeAttribute('aria-describedby'));
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  describe('TwCollapse', () => {
    test('toggle shows and hides', () => {
      const btn = document.getElementById('collapse-btn');
      const el = document.getElementById('collapse-1');

      btn.click();
      expect(el.classList.contains('tw-show')).toBe(true);
      expect(btn.getAttribute('aria-expanded')).toBe('true');

      btn.click();
      expect(el.classList.contains('tw-show')).toBe(false);
      expect(btn.getAttribute('aria-expanded')).toBe('false');
    });
  });

  describe('TwDropdown', () => {
    test('toggle shows menu', () => {
      const btn = document.getElementById('dropdown-btn');
      const menu = document.getElementById('dropdown-menu');

      btn.click();
      expect(menu.classList.contains('tw-show')).toBe(true);
      expect(btn.getAttribute('aria-expanded')).toBe('true');
    });

    test('keeps a fixed dropdown within the horizontal and vertical viewport edges', () => {
      const btn = document.getElementById('dropdown-btn');
      const menu = document.getElementById('dropdown-menu');
      const originalParent = menu.parentElement;
      const innerHeight = Object.getOwnPropertyDescriptor(window, 'innerHeight');
      const innerWidth = Object.getOwnPropertyDescriptor(window, 'innerWidth');
      const buttonRect = jest.spyOn(btn, 'getBoundingClientRect').mockReturnValue({ left: 10, right: 70, top: 200, bottom: 230 });
      const menuRect = jest.spyOn(menu, 'getBoundingClientRect').mockReturnValue({ width: 320, height: 250 });
      window.TwDropdown.closeAll();
      delete btn._twDropdown;
      Object.defineProperty(window, 'innerHeight', { configurable: true, value: 400 });
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: 800 });
      btn.setAttribute('data-tw-dropdown-fixed', '');
      btn.setAttribute('data-tw-dropdown-auto-flip', '');

      try {
        btn.click();
        expect(menu.parentElement).toBe(document.body);
        expect(menu.classList.contains('tw-dropdown-menu-end')).toBe(false);
        expect(menu.classList.contains('tw-dropup')).toBe(true);
        expect(menu.style.left).toBe('10px');
        expect(menu.style.right).toBe('');
        expect(menu.style.top).toBe('');
        expect(menu.style.bottom).toBe('200px');
        expect(menu.style.getPropertyValue('--tw-dropdown-available-height')).toBe('192px');

        btn.click();
        expect(menu.parentElement).toBe(originalParent);
        expect(menu.style.getPropertyValue('--tw-dropdown-available-height')).toBe('');
        buttonRect.mockReturnValue({ left: 700, right: 760, top: 100, bottom: 130 });
        btn.click();
        expect(menu.parentElement).toBe(document.body);
        expect(menu.classList.contains('tw-dropdown-menu-end')).toBe(false);
        expect(menu.classList.contains('tw-dropup')).toBe(false);
        expect(menu.style.left).toBe('440px');
        expect(menu.style.right).toBe('');
        expect(menu.style.top).toBe('130px');

        btn.click();
        buttonRect.mockReturnValue({ left: 150, right: 200, top: 200, bottom: 230 });
        Object.defineProperty(window, 'innerWidth', { configurable: true, value: 375 });
        btn.click();
        expect(menu.style.left).toBe('47px');
        expect(menu.classList.contains('tw-dropdown-menu-end')).toBe(false);
      } finally {
        window.TwDropdown.closeAll();
        buttonRect.mockRestore();
        menuRect.mockRestore();
        btn.removeAttribute('data-tw-dropdown-fixed');
        btn.removeAttribute('data-tw-dropdown-auto-flip');
        delete btn._twDropdown;
        Object.defineProperty(window, 'innerHeight', innerHeight);
        Object.defineProperty(window, 'innerWidth', innerWidth);
      }
    });

    test('restores initial alignment for fixed dropdowns without auto-flip', () => {
      const btn = document.getElementById('dropdown-btn');
      const menu = document.getElementById('dropdown-menu');
      const buttonRect = jest.spyOn(btn, 'getBoundingClientRect').mockReturnValue({ left: 120, right: 180, top: 40, bottom: 70 });
      const menuRect = jest.spyOn(menu, 'getBoundingClientRect').mockReturnValue({ width: 160, height: 80 });
      window.TwDropdown.closeAll();
      delete btn._twDropdown;
      btn.setAttribute('data-tw-dropdown-fixed', '');

      try {
        btn.click();
        expect(menu.classList.contains('tw-dropdown-menu-end')).toBe(false);

        btn.click();
        expect(menu.classList.contains('tw-dropdown-menu-end')).toBe(true);
      } finally {
        window.TwDropdown.closeAll();
        buttonRect.mockRestore();
        menuRect.mockRestore();
        btn.removeAttribute('data-tw-dropdown-fixed');
        delete btn._twDropdown;
      }
    });

    test('click outside closes menu', () => {
      const btn = document.getElementById('dropdown-btn');
      const menu = document.getElementById('dropdown-menu');

      btn.click();
      document.body.click();
      expect(menu.classList.contains('tw-show')).toBe(false);
      expect(btn.getAttribute('aria-expanded')).toBe('false');
    });

    test('escape closes menu', () => {
      const btn = document.getElementById('dropdown-btn');
      const menu = document.getElementById('dropdown-menu');

      btn.click();
      const event = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true });
      document.dispatchEvent(event);

      expect(menu.classList.contains('tw-show')).toBe(false);
      expect(btn.getAttribute('aria-expanded')).toBe('false');
    });
  });

  describe('TwModal', () => {
    test('open adds tw-show and body lock', () => {
      const btn = document.getElementById('modal-open');
      const modal = document.getElementById('test-modal');

      btn.click();
      jest.advanceTimersByTime(300);

      expect(modal.classList.contains('tw-show')).toBe(true);
      expect(document.body.classList.contains('tw-modal-open')).toBe(true);
      expect(document.querySelector('.tw-modal-backdrop')).not.toBeNull();
    });

    test('dismiss removes tw-show', () => {
      const btn = document.getElementById('modal-open');
      const modal = document.getElementById('test-modal');
      const close = document.getElementById('modal-close');

      btn.click();
      jest.advanceTimersByTime(300);
      close.click();
      jest.advanceTimersByTime(300);

      expect(modal.classList.contains('tw-show')).toBe(false);
      expect(document.body.classList.contains('tw-modal-open')).toBe(false);
      expect(document.querySelector('.tw-modal-backdrop')).toBeNull();
    });

    test('escape closes modal', () => {
      const btn = document.getElementById('modal-open');
      const modal = document.getElementById('test-modal');

      btn.click();
      jest.advanceTimersByTime(300);
      const event = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true });
      document.dispatchEvent(event);
      jest.advanceTimersByTime(300);

      expect(modal.classList.contains('tw-show')).toBe(false);
      expect(document.body.classList.contains('tw-modal-open')).toBe(false);
    });

    test('confirm uses the project modal instead of the browser dialog', () => {
      const onConfirm = jest.fn();
      const modal = window.TwModal.confirm({
        title: 'Delete',
        message: 'Are you sure?',
        itemTitle: 'Example item',
        itemTitleLabel: 'Item',
        irreversible: true,
        irreversibleLabel: 'Cannot be undone.',
        confirmLabel: 'Delete',
        cancelLabel: 'Cancel',
        onConfirm,
      });

      expect(modal.classList.contains('tw-modal')).toBe(true);
      expect(modal.textContent).toContain('Are you sure?');
      expect(modal.textContent).toContain('Item: Example item');
      expect(modal.textContent).toContain('Cannot be undone.');
      expect(modal.querySelector('.tw-btn-close').innerHTML).toBe('<i class="fas fa-times" aria-hidden="true"></i>');
      expect(modal.querySelector('.tw-btn-close').getAttribute('aria-label')).toBe('Cancel');
      expect(modal.querySelector('.tw-modal-footer [data-tw-dismiss="modal"]').textContent).toBe('Cancel');
      jest.advanceTimersByTime(300);
      modal.querySelector('[data-tw-confirm-action]').click();
      expect(onConfirm).toHaveBeenCalledTimes(1);
      jest.advanceTimersByTime(300);
      expect(document.body.contains(modal)).toBe(false);
    });
  });

  describe('TwPopover', () => {
    test('click shows popover', () => {
      const btn = document.getElementById('popover-btn');

      btn.click();
      const popover = document.querySelector('.tw-popover');

      expect(popover).not.toBeNull();
      expect(popover.classList.contains('tw-show')).toBe(true);
      expect(popover.textContent).toContain('Title');
      expect(popover.textContent).toContain('Body');
    });

    test('click on trigger toggles popover', () => {
      const btn = document.getElementById('popover-btn');

      btn.click();
      expect(document.querySelector('.tw-popover')).not.toBeNull();
      btn.click();
      expect(document.querySelector('.tw-popover')).toBeNull();
      expect(btn.hasAttribute('aria-describedby')).toBe(false);
    });

    test('manual trigger closes on outside click', () => {
      const btn = document.getElementById('popover-btn');
      const instance = window.TwPopover.getInstance(btn);
      if (instance) instance.dispose();

      const manual = new window.TwPopover(btn, { trigger: 'manual', html: true });
      manual.show();

      expect(document.querySelector('.tw-popover')).not.toBeNull();
      document.body.click();

      expect(document.querySelector('.tw-popover')).toBeNull();
      expect(btn.hasAttribute('aria-describedby')).toBe(false);
    });
  });

  describe('TwTab', () => {
    test('switch tab shows pane', () => {
      const linkA = document.getElementById('tab-a-link');
      const linkB = document.getElementById('tab-b-link');
      const paneA = document.getElementById('tab-a');
      const paneB = document.getElementById('tab-b');

      linkB.click();

      expect(paneB.classList.contains('tw-show')).toBe(true);
      expect(paneA.classList.contains('tw-show')).toBe(false);
      expect(linkB.classList.contains('tw-active')).toBe(true);
      expect(linkA.classList.contains('tw-active')).toBe(false);
    });
  });

  describe('TwTooltip', () => {
    test('initAll is idempotent for dynamic elements and preserves focus triggers', () => {
      const btn = document.createElement('button');
      btn.dataset.twToggle = 'tooltip';
      btn.dataset.twTrigger = 'focus';
      btn.title = 'Focus tooltip';
      document.body.appendChild(btn);

      window.TwTooltip.initAll(btn);
      const instance = window.TwTooltip.getInstance(btn);
      window.TwTooltip.initAll(btn);

      expect(window.TwTooltip.getInstance(btn)).toBe(instance);
      expect(btn.hasAttribute('title')).toBe(false);

      btn.dispatchEvent(new FocusEvent('focus'));
      expect(document.querySelector('.tw-tooltip')?.textContent).toBe('Focus tooltip');

      btn.dispatchEvent(new FocusEvent('blur'));
      expect(document.querySelector('.tw-tooltip')).toBeNull();
      instance.dispose();
      expect(btn.getAttribute('title')).toBe('Focus tooltip');
      btn.remove();
    });

    test('mouseenter creates tooltip', () => {
      const btn = document.getElementById('tooltip-btn');

      btn.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
      const tip = document.querySelector('.tw-tooltip');

      expect(tip).not.toBeNull();
      expect(tip.classList.contains('tw-show')).toBe(true);
      expect(tip.textContent).toBe('Tooltip');
    });

    test('mouseleave removes tooltip', () => {
      const btn = document.getElementById('tooltip-btn');

      btn.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
      btn.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));

      expect(document.querySelector('.tw-tooltip')).toBeNull();
      expect(btn.hasAttribute('aria-describedby')).toBe(false);
    });
  });
});

describe('Category manager', () => {
  beforeEach(() => {
    document.body.insertAdjacentHTML('beforeend', `
      <div id="category-modal">
        <ul id="catMgrList"></ul>
        <div id="catMgrError" class="tw-d-none"></div>
        <input id="catMgrNewName">
        <input id="catMgrNewDesc">
        <button id="catMgrAddBtn" type="button">Add</button>
      </div>
    `);
    require('../../../home/js/category-manager.js');
    window.initCategoryManager('category-modal', { list: '/categories/' }, {
      category: 'Category',
      description: 'Description',
      error: 'Request failed',
      name_req: 'Name required',
      items_suffix: 'items',
    });
  });

  afterEach(() => {
    document.getElementById('category-modal')?.remove();
    document.getElementById('manageCategoriesModal')?.remove();
    document.querySelector('[data-category-manager-config]')?.remove();
    delete window.apiFetch;
  });

  test('disables add controls while saving and restores them after success', async () => {
    let resolveRequest;
    window.apiFetch = jest.fn(() => new Promise((resolve) => { resolveRequest = resolve; }));
    const name = document.getElementById('catMgrNewName');
    const add = document.getElementById('catMgrAddBtn');
    name.value = 'New category';

    add.click();

    expect(add.disabled).toBe(true);
    expect(name.disabled).toBe(true);
    expect(document.getElementById('category-modal').getAttribute('aria-busy')).toBe('true');

    resolveRequest({ ok: true, json: () => Promise.resolve({ id: 1, name: 'New category' }) });
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(add.disabled).toBe(false);
    expect(name.disabled).toBe(false);
    expect(document.getElementById('category-modal').getAttribute('aria-busy')).toBe('false');
  });

  test('shows a message when the API request fails', async () => {
    window.apiFetch = jest.fn(() => Promise.reject(new Error('offline')));
    const name = document.getElementById('catMgrNewName');
    name.value = 'New category';

    document.getElementById('catMgrAddBtn').click();
    await new Promise((resolve) => setTimeout(resolve, 0));

    const error = document.getElementById('catMgrError');
    expect(error.textContent).toBe('Request failed');
    expect(error.classList.contains('tw-d-none')).toBe(false);
  });

  test('initializes the modal from a config element on page content load', () => {
    document.body.insertAdjacentHTML('beforeend', `
      <div id="manageCategoriesModal">
        <ul id="catMgrList"></ul>
        <div id="catMgrError" class="tw-d-none"></div>
        <input id="catMgrNewName">
        <input id="catMgrNewDesc">
        <button id="catMgrAddBtn" type="button">Add</button>
      </div>
      <div class="tw-d-none" data-category-manager-config
        data-list-url="/api/categories/"
        data-reorder-url="/api/categories/reorder/"
        data-with-items="false"
        data-confirm-del="Delete {n}?"
        data-edit="Edit" data-cancel="Cancel" data-save="Save" data-delete="Delete"
        data-category="Category" data-description="Description"
        data-irreversible="Irreversible" data-protected="Protected"
        data-and-more="and {n} more" data-name-req="Name required"
        data-load-error="Load failed" data-error="Error"></div>
    `);
    window.apiFetch = jest.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve({ categories: [] }) }));

    document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));

    const config = document.querySelector('[data-category-manager-config]');
    expect(config.dataset.categoryManagerInitialized).toBe('true');
    document.getElementById('manageCategoriesModal').dispatchEvent(new CustomEvent('show.tw.modal'));
    expect(window.apiFetch).toHaveBeenCalledWith('/api/categories/', expect.objectContaining({ method: 'GET' }));
  });
});
