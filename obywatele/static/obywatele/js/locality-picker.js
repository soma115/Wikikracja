// Locality catalog autocomplete picker.
//
// Enhances the server-rendered widget (hidden id input + visible text input)
// into an ARIA combobox searching the locality catalog of the selected
// country. The selection is the hidden id; typed text alone is never a value.
// DOM-independent state transitions live in createState() for isolated tests.

window.WikikracjaLocalityPicker = window.WikikracjaLocalityPicker || {};

window.WikikracjaLocalityPicker.createState = function() {
	return {
		items: [],
		activeIndex: -1,
		open: false,

		setItems(items) {
			this.items = items.slice();
			this.activeIndex = items.length > 0 ? 0 : -1;
			this.open = true;
		},

		close() {
			this.open = false;
			this.activeIndex = -1;
		},

		move(delta) {
			if (this.items.length === 0) return;
			if (!this.open) {
				this.open = true;
				this.activeIndex = delta > 0 ? 0 : this.items.length - 1;
				return;
			}
			const count = this.items.length;
			this.activeIndex = ((this.activeIndex + delta) % count + count) % count;
		},

		activeItem() {
			return this.activeIndex >= 0 ? this.items[this.activeIndex] : null;
		},

		clear() {
			this.items = [];
			this.close();
		},
	};
};

window.WikikracjaLocalityPicker.initRoot = function(root) {
	if (root.dataset.localityPickerInitialized === 'true') return;
	root.dataset.localityPickerInitialized = 'true';

	const hidden = root.querySelector('[data-locality-id]');
	const input = root.querySelector('[data-locality-input]');
	const listbox = root.querySelector('[data-locality-listbox]');
	if (!hidden || !input || !listbox) return;

	const createState = window.WikikracjaLocalityPicker.createState;
	const state = createState();
	const searchUrl = root.dataset.searchUrl;
	let searchTimer = null;
	let requestSequence = 0;

	function form() {
		return input.closest('form');
	}

	function countrySelect() {
		const ownerForm = form();
		return ownerForm ? ownerForm.querySelector('[name="country"]') : null;
	}

	function countryCode() {
		const select = countrySelect();
		return select ? select.value.trim().toUpperCase() : '';
	}

	function hideListbox() {
		state.close();
		listbox.classList.remove('tw-show');
		listbox.replaceChildren();
		input.setAttribute('aria-expanded', 'false');
		input.removeAttribute('aria-activedescendant');
	}

	function statusRow(text, extraClass) {
		const row = document.createElement('div');
		row.className = `tw-dropdown-item tw-locality-status ${extraClass || ''}`;
		row.setAttribute('role', 'presentation');
		row.textContent = text;
		return row;
	}

	function attributionRow() {
		const row = document.createElement('div');
		row.className = 'tw-dropdown-item tw-locality-attribution';
		row.setAttribute('role', 'presentation');
		row.textContent = '© GeoNames.org';
		return row;
	}

	function render() {
		if (!state.open) {
			hideListbox();
			return;
		}
		const options = state.items.map((item, index) => {
			const option = document.createElement('button');
			option.type = 'button';
			option.className = 'tw-dropdown-item tw-block tw-w-full tw-text-start';
			option.id = `${input.id}_option_${index}`;
			option.setAttribute('role', 'option');
			option.setAttribute('aria-selected', index === state.activeIndex ? 'true' : 'false');
			if (index === state.activeIndex) option.classList.add('tw-active');
			const name = document.createElement('span');
			name.textContent = item.name;
			option.appendChild(name);
			if (item.context) {
				const context = document.createElement('small');
				context.className = 'tw-text-muted tw-ms-1';
				context.textContent = `(${item.context})`;
				option.appendChild(context);
			}
			option.addEventListener('mousedown', event => {
				event.preventDefault();
				pick(item);
			});
			return option;
		});
		if (options.length === 0) {
			listbox.replaceChildren(statusRow(root.dataset.labelNoResults || 'No matching localities'));
		} else {
			listbox.replaceChildren(...options, attributionRow());
		}
		listbox.classList.add('tw-show');
		input.setAttribute('aria-expanded', 'true');
		const active = state.activeItem();
		if (active) {
			input.setAttribute('aria-activedescendant', `${input.id}_option_${state.activeIndex}`);
		} else {
			input.removeAttribute('aria-activedescendant');
		}
	}

	function renderStatus(key, fallback) {
		state.open = true;
		state.items = [];
		state.activeIndex = -1;
		listbox.replaceChildren(statusRow(root.dataset[key] || fallback));
		listbox.classList.add('tw-show');
		input.setAttribute('aria-expanded', 'true');
	}

	function pick(item) {
		hidden.value = String(item.id);
		input.value = item.label || item.name;
		hideListbox();
		input.focus();
	}

	function search(query) {
		const sequence = ++requestSequence;
		const code = countryCode();
		if (!code) {
			renderStatus('labelCountryRequired', 'Select a country first');
			return;
		}
		renderStatus('labelLoading', 'Searching…');
		const params = new URLSearchParams({country: code, q: query});
		fetch(`${searchUrl}?${params}`)
			.then(response => {
				if (!response.ok) throw new Error(`HTTP ${response.status}`);
				return response.json();
			})
			.then(data => {
				if (sequence !== requestSequence) return;
				if (input.value.trim() !== query) return;
				state.setItems(data.results || []);
				render();
			})
			.catch(() => {
				if (sequence !== requestSequence) return;
				renderStatus('labelError', 'Search unavailable');
			});
	}

	input.addEventListener('input', function() {
		// Typed text is never a value: any edit invalidates the picked id.
		hidden.value = '';
		clearTimeout(searchTimer);
		const query = input.value.trim();
		if (query.length < 2) {
			hideListbox();
			return;
		}
		searchTimer = setTimeout(() => search(query), 250);
	});

	input.addEventListener('keydown', function(event) {
		if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
			if (state.items.length === 0) return;
			event.preventDefault();
			state.move(event.key === 'ArrowDown' ? 1 : -1);
			render();
		} else if (event.key === 'Enter') {
			const active = state.activeItem();
			if (state.open && active) {
				event.preventDefault();
				pick(active);
			}
		} else if (event.key === 'Escape' && state.open) {
			event.preventDefault();
			hideListbox();
		}
	});

	input.addEventListener('blur', function() {
		// mousedown on an option beats blur; whatever remains open collapses here.
		setTimeout(hideListbox, 150);
	});

	input.addEventListener('focus', function() {
		if (state.items.length > 0 && input.value.trim().length >= 2) {
			state.open = true;
			render();
		}
	});

	const select = countrySelect();
	if (select) {
		// A country change invalidates any pick from the previous country.
		select.addEventListener('change', function() {
			hidden.value = '';
			input.value = '';
			hideListbox();
		});
	}
};

window.WikikracjaLocalityPicker.init = function() {
	document.querySelectorAll('[data-locality-picker]').forEach(root => window.WikikracjaLocalityPicker.initRoot(root));
};

(function() {
	function pageIsSwapping() {
		const htmxConfig = window.htmx?.config;
		return Boolean(htmxConfig && (
			document.body.classList.contains(htmxConfig.swappingClass) ||
			document.body.classList.contains(htmxConfig.settlingClass)
		));
	}

	if (window.WikikracjaLocalityPicker.lifecycleInitialized) return;
	window.WikikracjaLocalityPicker.lifecycleInitialized = true;
	if (!pageIsSwapping()) {
		window.wkOnReady(function() { window.WikikracjaLocalityPicker.init(); });
	}
	document.addEventListener('wk:page-content-loaded', function() {
		if (pageIsSwapping()) return;
		window.WikikracjaLocalityPicker.init();
	});
})();
