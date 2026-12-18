/**
 * Lightweight project-owned Tailwind dropdown component.
 */
(function () {
  'use strict';

  function TwDropdown(toggle, options) {
    this._toggle = toggle;
    this._options = Object.assign({ fixed: false }, options || {});
    this._menu = this._getMenu();
    this._initialMenuEnd = Boolean(this._menu && this._menu.classList.contains('tw-dropdown-menu-end'));
    this._isShown = false;
    this._menuPlaceholder = null;
  }

  TwDropdown.getInstance = function (toggle) {
    return toggle ? toggle._twDropdown : null;
  };

  TwDropdown.getOrCreateInstance = function (toggle, options) {
    if (!toggle) return null;
    let instance = TwDropdown.getInstance(toggle);
    if (!instance) {
      instance = new TwDropdown(toggle, options);
      toggle._twDropdown = instance;
    }
    return instance;
  };

  TwDropdown.prototype._getMenu = function () {
    const target = this._toggle.getAttribute('data-tw-target');
    if (target) return document.querySelector(target);
    const parent = this._toggle.closest('.tw-dropdown');
    return parent ? parent.querySelector('.tw-dropdown-menu') : this._toggle.nextElementSibling;
  };

  TwDropdown.prototype.show = function () {
    if (this._isShown || !this._menu) return;
    this._isShown = true;
    if (this._options.fixed && this._toggle.hasAttribute('data-tw-dropdown-auto-flip')) {
      this._portalMenu();
    }
    this._menu.classList.add('tw-show');
    this._toggle.setAttribute('aria-expanded', 'true');
    this._position();
  };

  TwDropdown.prototype.hide = function () {
    if (!this._isShown || !this._menu) return;
    this._isShown = false;
    this._menu.classList.remove('tw-show');
    this._toggle.setAttribute('aria-expanded', 'false');
    this._resetPosition();
    this._restoreMenu();
  };

  TwDropdown.prototype.toggle = function () {
    if (this._isShown) this.hide(); else this.show();
  };

  TwDropdown.prototype._portalMenu = function () {
    if (!this._menu.parentNode || this._menu.parentNode === document.body) return;
    this._menuPlaceholder = document.createComment('tw-dropdown-menu');
    this._menu.parentNode.insertBefore(this._menuPlaceholder, this._menu);
    document.body.appendChild(this._menu);
  };

  TwDropdown.prototype._restoreMenu = function () {
    if (!this._menuPlaceholder) return;
    if (this._menuPlaceholder.parentNode) {
      this._menuPlaceholder.parentNode.insertBefore(this._menu, this._menuPlaceholder);
      this._menuPlaceholder.remove();
    } else {
      this._menu.remove();
    }
    this._menuPlaceholder = null;
  };

  TwDropdown.prototype._position = function () {
    const autoFlip = this._toggle.hasAttribute('data-tw-dropdown-auto-flip');
    if (!this._options.fixed && !autoFlip) return;

    const rect = this._toggle.getBoundingClientRect();
    const menuRect = this._menu.getBoundingClientRect();
    const gutter = 8;
    let alignEnd = this._initialMenuEnd;
    let openUp = false;

    if (autoFlip) {
      const overflowsLeft = rect.right - menuRect.width < gutter;
      const overflowsRight = rect.left + menuRect.width > window.innerWidth - gutter;

      if (overflowsLeft && !overflowsRight) {
        alignEnd = false;
      } else if (overflowsRight && !overflowsLeft) {
        alignEnd = true;
      } else if (overflowsLeft && overflowsRight) {
        const spaceLeft = rect.right - gutter;
        const spaceRight = window.innerWidth - gutter - rect.left;
        alignEnd = spaceLeft >= spaceRight;
      }

      const spaceAbove = Math.max(0, rect.top - gutter);
      const spaceBelow = Math.max(0, window.innerHeight - rect.bottom - gutter);
      openUp = menuRect.height > spaceBelow && spaceAbove > spaceBelow;
      const availableHeight = openUp ? spaceAbove : spaceBelow;
      this._menu.style.setProperty('--tw-dropdown-available-height', `${availableHeight}px`);
      if (!this._options.fixed) {
        this._menu.classList.toggle('tw-dropdown-menu-end', alignEnd);
      }
      this._menu.classList.toggle('tw-dropup', openUp);
    }

    if (this._options.fixed) {
      const desiredLeft = alignEnd ? rect.right - menuRect.width : rect.left;
      const maxLeft = Math.max(gutter, window.innerWidth - menuRect.width - gutter);
      const left = Math.min(Math.max(gutter, desiredLeft), maxLeft);
      this._menu.classList.remove('tw-dropdown-menu-end');
      this._menu.style.position = 'fixed';
      this._menu.style.left = `${left}px`;
      this._menu.style.right = '';
      this._menu.style.top = openUp ? '' : `${rect.bottom}px`;
      this._menu.style.bottom = openUp ? `${window.innerHeight - rect.top}px` : '';
    }
  };

  TwDropdown.prototype._resetPosition = function () {
    const autoFlip = this._toggle.hasAttribute('data-tw-dropdown-auto-flip');
    this._menu.style.position = '';
    this._menu.style.top = '';
    this._menu.style.left = '';
    this._menu.style.right = '';
    this._menu.style.bottom = '';
    this._menu.style.removeProperty('--tw-dropdown-available-height');
    if (this._options.fixed || autoFlip) {
      this._menu.classList.toggle('tw-dropdown-menu-end', this._initialMenuEnd);
    }
    if (autoFlip) {
      this._menu.classList.remove('tw-dropup');
    }
  };

  let openDropdown = null;

  function closeOpenDropdown() {
    if (openDropdown) {
      openDropdown.hide();
      openDropdown = null;
    }
  }

  document.addEventListener('click', function (e) {
    const item = e.target.closest('.tw-dropdown-item');
    if (item && !item.hasAttribute('data-tw-toggle')) {
      closeOpenDropdown();
    }

    const toggle = e.target.closest('[data-tw-toggle="dropdown"]');
    if (toggle) {
      e.preventDefault();
      e.stopPropagation();
      const options = { fixed: toggle.hasAttribute('data-tw-dropdown-fixed') };
      const instance = TwDropdown.getOrCreateInstance(toggle, options);
      if (!instance) return;

      if (openDropdown && openDropdown !== instance) closeOpenDropdown();
      instance.toggle();
      openDropdown = instance._isShown ? instance : null;
      return;
    }

    if (openDropdown && openDropdown._menu && openDropdown._menu.contains(e.target)) return;
    closeOpenDropdown();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeOpenDropdown();
  });

  document.addEventListener('htmx:beforeHistorySave', closeOpenDropdown);

  TwDropdown.closeAll = closeOpenDropdown;

  window.TwDropdown = TwDropdown;
})();
