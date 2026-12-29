# Adding and maintaining UI in Wikikracja

This document describes how to add or change user interface code without fragmenting the visual language of Wikikracja. It applies to Django templates, Tailwind CSS, JavaScript interactions, forms and reusable page components.

The guiding rule is simple: **reuse the shared pattern first; extend it when necessary; introduce a new pattern only when the existing one cannot express the requirement.**

For the visual reference and icon semantics, always consult [`UI_STANDARDS.html`](UI_STANDARDS.html).

## 1. Sources of truth

| Concern | Authoritative source |
| --- | --- |
| Visual patterns and icon meanings | `docs/UI_STANDARDS.html` |
| Theme tokens | `home/static/home/css/tokens.css` |
| Tailwind source and shared components | `home/static/home/css/tailwind.css` |
| Generated CSS | `home/static/home/css/tailwind.build.css` — generated, never edit manually |
| Shared page partials | `home/templates/home/includes/` |
| Crispy/Tailwind form templates | `home/templates/tw/` |
| Shared UI behavior | `home/static/common/js/tw-*.js` |
| Global application behavior | `home/static/home/js/app.js` as the thin ES-module entry point plus focused modules in `home/static/home/js/`; view-specific behavior belongs in view-scoped scripts |
| Shared ready handler | `window.wkOnReady` in `home/static/common/js/dom-utils.js` |
| Mobile media query | `window.wkMobileMedia` from `home/static/common/js/breakpoints.js` |
| Migration history | `docs/TAILWIND_UI_GUIDE.md` |

Do not create another module-specific stylesheet, duplicate a shared partial, or edit generated `static/` output by hand.

## 2. Before changing a page

1. Search these locations for an existing implementation:
   - `home/templates/home/includes/`
   - `home/templates/tw/`
   - `home/static/common/js/`
   - `docs/UI_STANDARDS.html`
2. Identify the page type: list/grid, detail, form, dashboard tile, modal, dropdown or another established pattern.
3. Keep responsibilities separate:
   - Tailwind/CSS controls presentation;
   - JavaScript controls interaction and state transitions;
   - Django views, forms and services provide data and permissions.
4. Decide whether the change extends an existing component or introduces a new pattern.
5. Do not modify `docs/TODO.md` unless the user explicitly asks for it. Do not edit generated CSS or collectstatic output manually.

## 3. Page structure

### 3.1 List and grid pages

List/grid pages use this anatomy:

1. module header;
2. optional stepper;
3. optional toolbar;
4. optional grouping or filters;
5. `tw-proposals-list` with `data-view-container`;
6. shared empty state when there are no results.

The shared stepper is also rendered on module detail pages and on every create/edit form. On forms it provides module navigation, so do not add a separate “Back” link to the list. Keep a “Cancel” action only when it discards changes or returns to the edited detail page. Detail pages must derive the active step from the canonical domain status or preserved list context, not from the detail URL name; informational pages should activate the stepper info control instead of a content step.

Use:

- `home/templates/home/includes/toolbar.html` for sorting, filtering, search and view switching;
- `data-view="list|grid|compact"` on view controls;
- `data-view-container` on the view root;
- `data-view-only="list|grid|compact"` for view-specific content;
- `PagePrefs` and `applyView` in `home/static/home/js/page-prefs.js` for persistence and switching.

The list view is compact and shows less information. The grid view may show more content and use taller cards. Do not create a separate module-specific list/grid implementation when the shared toolbar and `tw-proposals-list` can express the page.

### 3.2 Detail pages

Every detail page uses `home/templates/home/includes/detail_header.html` for its main header and a `tw-container tw-my-4` page container. The standard page anatomy is:

```text
tw-container tw-my-4
├── detail_header
├── tw-card — podstawowe informacje
├── tw-card — akcje lub formularz domenowy
└── tw-card — sekcje dodatkowe
```

The partial accepts:

- `title` — required;
- `back_url` and `back_label` — optional navigation back to a list;
- `back_include` — optional contextual back-link partial when navigation needs `data-tw-back`;
- `badges_include` — optional status badges partial;
- `meta_include` — optional metadata partial;
- `actions_include` — optional action buttons partial;
- `navigation_include` — optional Previous/Next controls partial;
- `extra_class` — optional additional class.

The partial standardizes the header only. It does **not** remove or replace module-specific content. Voting arguments, survey results, document attachments, task actions, chat links and other domain sections remain in the page or in their own partials.

#### Detail page contract

- Use one shared header and one primary back-navigation mechanism. Preserve the previous list context with `data-tw-back` when the page was opened from a contextual list.
- Keep global actions (edit, delete, back and Previous/Next) separate from domain actions (vote, sign, take responsibility, evaluate and add an argument). Keep domain actions in the body when they require a form or page-specific context.
- Render header action controls before navigation controls: Delete, Edit, Previous, Next. Icon-only controls require localized `title` and `aria-label`; unavailable navigation remains visible with `tw-disabled` and `aria-disabled="true"`.
- Keep exactly `1rem` between `detail_header` and the first content card. Do not add a second parent `gap` on that boundary.
- Use `tw-detail-meta` for a short, wrapping row of author, date, status and counters. Use `tw-detail-fields` for a multi-field label/value layout, typically on a semantic `<dl>`. Do not mix equivalent metadata variants without a domain reason.
- Use `h1` for the page title, `h2` for major sections and `h3` for subsections. Label content sections with `tw-detail-section-label`, `tw-detail-section-text` and `tw-detail-subsection`.
- Use `tw-card` for ordinary content and retain a domain-specific card or layout only when it improves understanding, for example argument columns, attachments, helper lists, profile fields or an embedded chat.
- Keep voting arguments chronological; on approved decisions, use a subtle divider before the first argument added after approval.
- Use shared empty states, form fields, buttons, badges and rich-text rendering. Do not hand-roll a module-specific replacement when an existing shared component expresses the same meaning.
- If the page includes an embedded chat for the same object, do not render a second standalone chat link.
- New detail pages must not introduce module-specific stylesheets, unprefixed visual classes, duplicate titles or duplicate back links.

#### Current detail-page coverage

The contract is implemented by these ten views:

- `obywatele/templates/obywatele/szczegoly.html`;
- `glosowania/templates/glosowania/szczegoly.html`;
- `ankiety/templates/ankiety/survey_detail.html`;
- `board/templates/board/post_detail.html`;
- `events/templates/events/event_detail.html`;
- `tasks/templates/tasks/task_detail.html`;
- `bookkeeping/templates/bookkeeping/asset_detail.html`;
- `bookkeeping/templates/bookkeeping/category_detail.html`;
- `bookkeeping/templates/bookkeeping/partner_detail.html`;
- `bookkeeping/templates/bookkeeping/transaction_detail.html`.

Domain-specific exceptions are intentional: voting arguments retain their two-column cards, tasks retain helper and evaluation sections, citizens retain profile fields, activity tabs and embedded chat, Board retains rich-text content and attachments, and bookkeeping retains relational fields linking to other detail pages.

#### Detail page implementation checklist

Before considering a detail page complete, verify:

- [ ] the page includes `detail_header.html` and `tw-container`;
- [ ] there is no duplicate title or back link;
- [ ] global and domain actions are separated;
- [ ] metadata uses `tw-detail-meta` or `tw-detail-fields` consistently;
- [ ] content sections use the shared `tw-detail-*` classes where no domain exception applies;
- [ ] forms use Crispy/Tailwind fields or `home/templates/tw/field.html`;
- [ ] rich text uses the shared `richtext` mechanism rather than `safe` output;
- [ ] empty results use `home/templates/home/includes/empty_state.html`;
- [ ] icon-only controls have accessible labels and visible focus;
- [ ] long content wraps without horizontal scrolling;
- [ ] the relevant UI guard and regression scan pass.

If an existing detail page has actions that do not fit `actions_include`, keep those actions in the page body while still using the shared header. Do not duplicate the title or move business logic into the shared partial.

### 3.3 Modals versus full pages

Use a modal only for a short, contextual operation on an object already visible on the current page. Typical modal operations are:

- a small edit of a subordinate element, such as an argument or category;
- a single state change;
- confirmation of a destructive action.

A modal must preserve the page context, fit the operation without complicated navigation, and remain usable on mobile. The number of fields is not the primary criterion: the semantic role of the operation is. A basic content type remains a full page even when one particular form happens to have few fields.

Use a full page for creating or editing a basic content type, or whenever the form is substantial, multi-section, includes uploads, autosave, dependencies, history, or other context that would make a modal difficult to understand. Examples include proposals, surveys, activities, events, documents, transactions, partners and profiles.

Destructive actions always use the project-owned modal confirmation model, never the browser-native `confirm()`. The shared partial `home/templates/home/includes/delete_modal.html` provides the common modal shell, header, cancel/submit actions, CSRF-protected POST and accessibility contract. Its text may vary by operation: for example, a simple confirmation, moving a document to the trash, or explaining dependencies. Do not duplicate the shell in module templates.

A destructive action must:

- use a real POST form with CSRF protection;
- state the actual consequence (permanent deletion versus moving to trash);
- provide an explicit Cancel action that closes the modal;
- keep the destructive submit action visually distinct;
- always show the title or identifying name of the item being deleted;
- render any object summary or dependency warning inside the modal when it is needed for an informed decision;
- explicitly state that the action cannot be undone whenever deletion is irreversible; reversible actions, such as moving an item to the trash, must not show that warning.

GET requests must not render standalone confirmation pages for actions exposed through the UI. Existing GET confirmation endpoints should be removed or redirected to the object context; the modal submits the canonical POST action.

### 3.4 Forms

Use the project Crispy/Tailwind form integration:

{% raw %}
```django
{% crispy form %}
```
{% endraw %}

When a field must be rendered separately, use `home/templates/tw/field.html` and the `crispy_classmap` filter. Do not hand-roll Bootstrap-style `form-control` or `is-invalid` wrappers.

For file uploads, use the shared `tw-file-upload` pattern: keep the native input inside the drop target, use `data-file-upload-single` for a single featured image, preserve selected files when the user adds another attachment batch, render a removable file list, and use `textContent` for filenames. A selected image should render an immediate thumbnail, while attachments should show a clear paperclip icon, filename and size. Validate file size on the server as the authoritative check; client-side feedback is only an aid. Avatar/featured-image limits use `UPLOAD_IMAGE_MAX_SIZE_MB`; Board attachment limits use `UPLOAD_ATTACHMENT_MAX_SIZE_MB`.

Use semantic HTML:

- `<a>` for navigation;
- `<button type="button">` for in-page actions;
- submit buttons inside forms for form submission.

### 3.5 Form submission channels

Wikikracja intentionally uses two submission channels, selected by the interaction type:

- **Full-page forms** such as profile, survey, document, event, task and bookkeeping forms use standard Django POST handling. Validation errors re-render the bound form with field data and errors; successful submissions use the established redirect and message flow. Generic saves reuse the existing translated `Saved.` message; keep action-specific message IDs where they already exist.
- **Contextual modals and asynchronous controls** such as category management and notification/theme toggles use JSON requests through `window.apiFetch`. They return structured success/error data, keep the current page context and update the component in place.

This separation is intentional, not a temporary inconsistency. Do not convert a substantial full-page form to JSON only for uniformity. Do not implement a modal/API operation as a full-page redirect. In both channels, use the same validation rules, translated messages, CSRF protection, accessible error presentation and disabled state during submission.

For JSON operations use the shared response semantics already established by category management: successful data for HTTP 2xx responses, structured validation errors for HTTP 400, permission errors for HTTP 401/403 and conflicts for HTTP 409. Full-page forms must preserve submitted values and errors when validation fails.

## 4. Shared components

Prefer these existing components before writing new markup:

- `tw-btn`, `tw-btn-primary`, `tw-btn-secondary`, `tw-btn-warning`, `tw-btn-danger`;
- `tw-btn-ghost` for low-emphasis or icon actions;
- `tw-btn-cta tw-btn-cta--round` for the shared add/primary CTA;
- `tw-btn-contact` with `data-contact-method` for brand-recognizable contact actions;
- `tw-btn-group` for segmented groups of related buttons (merged borders, e.g. the voice room controls in the topbar); children may be plain `tw-btn` or a `tw-dropdown` wrapper;
- `tw-form-actions tw-form-actions--top` and `tw-form-action-btn` for full-page form actions;
- `tw-card`, `tw-card-header`, `tw-card-body`;
- `tw-badge-*` for statuses and categories;
- `tw-alert` and its level variants;
- `home/templates/home/includes/empty_state.html`;
- `home/templates/home/includes/toolbar.html`;
- `home/templates/home/includes/stepper.html`;
- `home/templates/home/includes/detail_header.html`;
- `home/templates/home/includes/modal_header.html`;
- `home/templates/tw/` form/layout templates;
- the locality catalog picker (`obywatele/templates/obywatele/widgets/locality_picker.html`, `locality-picker.js`) for any form field that accepts a locality — selection is catalog-only, scoped to the form's country field; see `docs/LOCALITY_CATALOG.md` and section 12 of `UI_STANDARDS.html`.

Repeated empty states, card structures, counters, toolbars and modals should be extended centrally instead of copied into each application.

Plain-text URLs normally use `plain_links` when the whole address may be clickable. When the surrounding row or label already has its own activation behavior, use `plain_link_icons`: the address remains plain text (with the scheme hidden in the display) and only the adjacent `tw-inline-link-icon` anchor opens it in a new tab. This is the shared pattern for survey options; do not nest a second full-text link or add row-specific JavaScript for it.

For an add CTA that opens a contextual modal, pass `cta_modal_id` to the shared toolbar. It retains the round CTA treatment while binding the standard `data-tw-toggle="modal"` / `data-tw-target` contract.

### 3.6 Full-page form actions

Full-page create/edit forms place Cancel/View first and Save second in the upper-right action row, before the fields. Use `tw-form-actions tw-form-actions--top` inside the form and apply `tw-form-action-btn` to each action. The shared action buttons are compact 30px square icon controls, matching detail-header actions; provide localized `title` and `aria-label` values even when the visible text is visually hidden. Modal and inline edit actions keep their contextual footer placement.

## 5. CSS rules

### Naming and pipeline

- New visual classes use the `tw-` prefix.
- Module-specific classes such as `.ankiety-foo` or `.activity-bar` do not belong in `tailwind.css`.
- Use tokens from `tokens.css` instead of repeating colors, spacing or theme values.
- Use existing utilities and shared components before adding a new rule.
- Add dynamically generated class names to `tailwind.config.js` safelist when content scanning cannot discover them.
- After changing `tailwind.css` or `tailwind.config.js`, regenerate CSS with `npm run build:css`.
- Never hand-edit `home/static/home/css/tailwind.build.css`.

### Inline styles

Inline styles are allowed only for dynamic CSS custom properties, for example:

```html
<div style="--featured-img: url('{{ image.url }}')"></div>
<div style="--vote-progress: {{ percentage }}%"></div>
```

Static colors, spacing, dimensions and visibility belong in `tw-*` classes. JavaScript should use `classList` and `tw-d-none` for visibility, or `style.setProperty('--name', value)` for dynamic CSS variables. Do not assign `element.style.display`, `cssText`, colors or dimensions for ordinary UI state.

## 6. JavaScript and interaction

### Initialization

Use the shared ready handler for page initializers:

```javascript
window.wkOnReady(function () {
    // Initialize the page or component here.
});
```

`window.wkOnReady` runs the callback once whether the script loads before or after `DOMContentLoaded`. Keep initializers safe for pages where their target elements are absent and safe to call for dynamic content.

Use `window.wkOnPageContent` for page-specific ES modules that must initialize both on the initial render and after every boosted body swap. Because a module first evaluated inside swapped content can run once immediately and once more for `wk:page-content-loaded`, these callbacks must be idempotent. Delegated `document` listeners may instead be registered once for the lifetime of the persistent document.

Do not add another independent `DOMContentLoaded` listener when an existing shared initializer already handles the component. The shared component scripts in `home/static/common/js/` already implement their own ready-state handling and should not be duplicated.

### Script ownership and loading

- Keep `home/templates/home/base.html` limited to scripts needed across its pages. Load page-specific scripts in their owning templates and verify all consumers before moving shared dependencies.
- HTMX strips the entire `<head>` of the response when it swaps `<body>` on boost navigation, and scripts in the head never reach the page. Any script a page needs after in-app navigation must therefore be loaded globally in `base.html`; never rely on `{{ form.media }}` or head-only blocks for JavaScript, because they only work after a full page load. Widget scripts that self-initialize and re-initialize on the `wk:page-content-loaded` event (`richtext-input.js`, `textarea-counter.js`, `form-autosave.js`) are designed for global loading and must not also be duplicated through widget `Media`, or they would execute twice on full loads of form pages.
- Put repeated script dependencies in a shared template include. For example, `home/templates/home/includes/sortable_scripts.html` is used by the dashboard and category-management views that need Sortable.
- Keep `app.js` as a thin ES-module entry point; implement genuinely global behavior in focused modules under `home/static/home/js/`. `page-prefs.js` is the deliberate early-boot exception loaded as a classic script, because sidebar links must be patched before the first paint; do not import it again in `app.js`. Load any view-scoped script only in the templates that need it.
- Documents, Activities and Transactions use the same category filter in the shared toolbar. Render the applied choices from `current_categories`, keep the other supported GET values in `category_filter_fields`, and let the view render the filtered list and its links. Use the shared dropdown with native checkboxes and one submit, not client-side card hiding or a separate fetch and history flow.
- For the three-state sort buttons, use `core.utils.toolbar_sort_items()` with the view's normalized sort, order and supported query state. GET search forms keep the other supported parameters in hidden fields via `query_fields()`. Use `query_url()` to change individual parameters without dropping repeated values; views still decide which filters a navigation action should reset.
- Use `window.apiFetch()` for compatible same-origin JSON requests. Keep direct `fetch()` where the response is an HTML fragment or has different semantics; do not add a second general request helper.
- Do not reduce JavaScript by removing useful interactions or persisted preferences. Preserve `PagePrefs`, URL/history behavior and dashboard preferences unless a separate UX decision approves a change.
- Prefer native HTML and existing Django/JavaScript patterns. Add HTMX or Alpine.js only after a focused pilot shows a simpler result than the existing approach.

Use the existing interaction primitives and their `data-tw-*` contracts:

- `tw-modal.js`;
- `tw-dropdown.js`;
- `tw-collapse.js`;
- `tw-alert.js`;
- `tw-tooltip.js`;
- `tw-popover.js`;
- `tw-tab.js`.

`dom-utils.js` adds declarative form contracts that keep simple state-changing actions free of module JavaScript:

- `data-tw-autosubmit` on a checkbox or select submits its form on `change` and disables the control while the request is in flight — use it for toggle switches backed by a plain POST endpoint;
- `data-vote-submit` on a form guards against double submission and, when the clicked submitter carries `data-vote-confirm-message`/`data-vote-confirm-action`, first asks in a shared `TwModal.confirm`; optional extras are `data-vote-confirm-title`/`data-vote-confirm-cancel`/`data-vote-confirm-item-label` on the form and `data-vote-confirm-item-title`/`data-vote-confirm-irreversible` on the submitter;
- `data-preserve-scroll` on a form keeps the scroll position across the resulting full-page reload or HTMX body swap.

Ordinary CRUD actions (votes, approvals, toggles, small deletes) are plain POST forms with a redirect back to the `next` URL, re-rendered server-side. Do not rebuild their resulting DOM state in JavaScript; POST forms are excluded from HTMX boosting on purpose, so the browser performs the submission and the shared contracts above cover confirmation, double-submit protection and scroll restoration.

Do not use inline `onclick`.

### Clickable cards and rows

Use a native `<a href>` with the detail URL supplied by the view, including any list query parameters. A simple card can link its entire header. When a header has other actions, link the title and keep those actions independent. Leave long text selectable and avoid placing a stretched link over it or over interactive controls. Internal links follow the existing HTMX rules; the browser handles keyboard activation and opening new tabs.

For Activity links, save the read status before an ordinary same-tab navigation and then use `wkNavigate()` so chat links still load the full document. Leave modified clicks and middle-click to the browser. Use native buttons for read and bookmark actions.

### Hiding names for presentations

The citizen lists (`/obywatele/`, `/obywatele/poczekalnia/`) support a presentation mode that visually hides first and last names (see `docs/UI_STANDARDS.html`, section 19). Contract:

- name markup on those lists carries the `tw-citizen-name` marker class — add it to any new name rendering there; the citizen detail view uses the same class on the page title (via the `title_class` parameter of `home/includes/detail_header.html`), the avatar name heading, the username (below the avatar and in the "This is you" alert), the email and the Communicator / Phone field, with no separate toggle — the state is global;
- the `data-citizen-names-toggle` button in `obywatele/templates/obywatele/_citizens_search.html` toggles `data-citizen-names-hidden` on `<html>`, persisted in `localStorage` under `wikikracja:citizens:hide-names` and restored before paint by the anti-FOUC script in `base.html`;
- the blur, icon swap and active button state are pure CSS keyed off the `<html>` attribute, so HTMX swaps need no re-synchronization; the toggle logic lives in `obywatele/static/obywatele/js/citizens_list.js`.

The hiding is visual-only (screen sharing); it is not server-side anonymization.

### Dashboard tile visibility

Every authenticated-dashboard tile in `home/templates/home/home.html` carries a unique `data-tile-id` (see `docs/UI_STANDARDS.html`, section 7). The visibility contract:

- hidden tiles get the `tw-d-none` class server-side (no flash); the grid reflows on its own;
- the bottom "Customize tiles" bar (`#dashboard-tiles-bar`) and its panel are rendered by `home/static/home/js/dashboard-tiles.js`; row names are read from `.tw-tile-heading` in the DOM;
- the hidden tile ids are stored per user in `Uzytkownik.dashboard_hidden_tiles` (`null` = never customized), persisted via JSON POST to `/dashboard-tiles/` and validated against `DASHBOARD_TILE_IDS` in `home/services/dashboard.py`; newly activated citizens start with `DEFAULT_HIDDEN_DASHBOARD_TILES`, seeded in `count_citizens` at activation;
- adding a dashboard tile means: unique `data-tile-id`, entry in `DASHBOARD_TILE_IDS`, conditional hidden class in the template.

Tile *ordering* is a separate concern and stays in localStorage (`dashboardLayout-{user.id}`) via `initSortableGrid`; hidden tiles keep their position in the saved order.

### Screen-share overlay

The group voice room can share screens over LiveKit (see `docs/UI_STANDARDS.html`, section 21 and `docs/AUDIO.md`). Contract:

- the overlay container `#citizens-screen-share-overlay` lives in `base.html` with `hx-preserve`, so it survives HTMX navigation; tiles are created by `citizens_list.js` inside `#citizens-screen-share-grid`;
- it is an app-level overlay, not a `.tw-modal`: it must not block the page or steal focus; close via the header button or `Escape`;
- auto-open fires only on the 0→1+ remote-share transition and is suppressed for the rest of the "episode" after a deliberate close; the topbar indicator `[data-citizens-screen-share-indicator]` toggles the overlay manually (open/close, `aria-pressed` + `data-label`/`data-label-hide`) and uses `fa-eye` while the overlay is visible versus `fa-eye-slash` while it is hidden;
- on desktop (`(pointer: fine) and (min-width: 700px)`) the overlay is draggable via `.tw-screen-share-header` and resizable from every edge and corner within a 10 px hit zone; `#citizens-screen-share-resize` remains the keyboard-accessible bottom-right handle (arrow keys resize, Shift = larger step). Geometry is written as inline `left/top` plus `--tw-ss-width`/`--tw-ss-height` custom properties — inline `style.width/height` is banned by ui_guard — clamped to the viewport with 8 px margins and a 260×180 px minimum, and re-clamped on window resize; gestures stay disabled on mobile where the panel is near-fullscreen anyway;
- resizing is free-form (never coupled to the shared screen's aspect ratio). The sizing direction is container-driven, not content-driven: before the first manual resize the overlay derives its height from its width via `aspect-ratio: 8 / 5` (a near-perfect fit for landscape shares including the header); after a resize the explicit `--tw-ss-*` pixel values win. Inside, the grid rows fill the panel height (`grid-auto-rows: minmax(0, 1fr)`), the tile fills its row and the `.tw-screen-share-video` element fills the tile (`flex: 1 1 auto; min-height: 0`) — `object-fit: contain` always fits the whole incoming image inside the tile (letterboxing as needed), so no part of the picture ever overflows the overlay regardless of the window size or the shared content's proportions;
- `screen_share_audio` tracks attach to `#citizens-audio-tracks` like microphone audio but must stay out of VAD/"speaking" detection;
- screen sharing is single-occupant: when a remote screen-share subscription appears while the local user is sharing, the later claim wins — `citizens_list.js` records each remote share's `seenAt`/`sid` (`remoteScreenShareClaims`) and yields via `setScreenShareEnabled(false)` when the remote claim is clearly newer (>1 s) or wins the ±1 s simultaneity tiebreak by participant `sid`; the displaced sharer gets a `window.showToast` notice (`data-takeover-note` on the overlay);
- publishing requires `navigator.mediaDevices.getDisplayMedia`; the share button stays hidden where it is unavailable (e.g. mobile Safari);
- the share button follows the conversation-toggle tri-state from `docs/UI_STANDARDS.html`, section 22: grey/disabled when nobody else is waiting and the room is inactive, blue when screen sharing can start, green while it is active. Availability uses potential quorum — at least one other ready participant is enough because the click may join the local user; after such a click `citizens_list.js` must wait for the LiveKit connection before calling `setScreenShareEnabled(true)`. An active share must remain stoppable even if the start conditions later disappear.

### Voice floor control

The group voice room automatically grants a single voice floor to the first participant detected speaking; there is no hand-raising or click-based queue in v1. UI contract:

- the floor holder uses `fa-microphone-lines`, while participants whose microphones are temporarily blocked use warning-colored `fa-microphone-lines-slash`; ordinary enabled/muted states keep `fa-microphone`/`fa-microphone-slash`;
- blocked and floor states must carry localized `title`/`aria-label` text — color and icons are not the only signal;
- the floor state intentionally survives the speaker's 3-second silence grace period, so it is not the same signal as fast `.tw-voice-speaking` speech animation;
- blocked speakers receive only local warning cues through Web Audio; never route those cues into the LiveKit room or transcription capture;
- microphone publication and transcription availability are controlled by `citizens_list.js` and the server-owned floor state, not by CSS state or independent UI code. Implementation details live in `docs/AUDIO.md`.

### Meeting transcription indicator

The global meeting-transcription toggle lives in the `base.html` topbar next to the voice-room controls (`#global-transcription-toggle`, `hx-preserve`). Contract:

- state is global, not per-device: it arrives over the shared chat WebSocket as `transcription_state` and is re-fetched via `GET /meetings/api/transcription/` on load — WebSocket is not the only source of truth. The REST state also carries `room_active`, `ready_account_count` and `can_activate`; activation is allowed only with configured ASR and an active two-account room quorum, while turning off is always allowed;
- room availability is refreshed from `citizens_audio_room_state` WebSocket messages and the polling-backed `wk:citizens-audio-presence` CustomEvent, so a missed WebSocket broadcast does not leave the button stale indefinitely;
- while active, the icon blinks via `.tw-transcription-blink` (defined in `tailwind.css`, respects `prefers-reduced-motion`); `.tw-transcription-active` marks the button itself. Blinking means “transcription is enabled”, not “speech is currently being captured”, and an active transcription remains enabled/stoppable if the quorum is later lost;
- the button uses the shared tri-state: `tw-btn-secondary` + `tw-disabled` + `disabled` when activation is impossible, `tw-btn-primary` when it can be enabled, and `tw-btn-success` while enabled — never more than one of those button variants at a time;
- `meetings/static/meetings/js/transcription.js` is an ES module on the singleton `websocket-manager.js`; it never touches the LiveKit room — `citizens_list.js` announces microphone availability through the `wk:citizens-audio-mic` CustomEvent (`{track, active}`), and recording starts only when transcription is on AND the user is in the room with an unmuted published microphone and currently owns the voice floor;
- audio is captured as 16 kHz mono PCM WAV segments (~30 s) through `AudioContext` + `ScriptProcessorNode` routed through a zero-gain node (never played back locally) and POSTed as binary to `/meetings/api/transcription/segment/`.

## 7. Accessibility and localization

- Give icon-only controls a localized `aria-label` and/or `title`.
- Mark decorative icons with `aria-hidden="true"`.
- Keep `aria-pressed`, `aria-expanded`, `aria-controls` and `aria-hidden` synchronized with the actual state.
- Custom interactive elements need matching `role`, `tabindex` and Enter/Space behavior.
- Preserve visible focus styles and adequate contrast. Do not communicate state by color alone.
- Translate user-facing labels, titles, tooltips, empty states and error messages.
- Use the icon dictionary in `docs/UI_STANDARDS.html`. Do not introduce another icon for an existing meaning.

Current icon conventions include:

- `fa-floppy-disk` — save;
- `fa-rotate-left` — cancel/undo;
- `fa-check` — confirm/status OK;
- `fa-times` — close/reject;
- `fa-arrow-left` — back;
- `fa-pen` — edit;
- `fa-trash` — delete;
- `fa-plus` — add;
- `fa-list` / `fa-grip` — list/grid view;
- `fa-sort` with `fa-arrow-up` / `fa-arrow-down` — sorting state.
- `fa-microphone` / `fa-microphone-slash` — microphone enabled/muted state; `fa-microphone-lines` / `fa-microphone-lines-slash` — voice-floor holder / microphone temporarily blocked by another speaker.
- `fa-volume-high` — a user connected to the group voice room; this does not guarantee audible playback.
- `.tw-voice-bars` / `.tw-voice-bar` — GSM-style voice connection quality: the number of filled bars (`.tw-voice-bar-on`, toggled by JS) reflects the quality level and the marker's text color class reflects the state; never the sole carrier of meaning (pair with tooltip/`aria-label`).
- `fa-display` / `fa-display` (on `tw-btn-success`) / `fa-circle-notch` — screen-share button states in the voice room topbar (idle / sharing / pending — the monitor glyph is reused, state is carried by the green background); `fa-eye` / `fa-eye-slash` — remote shared-screen overlay visible/hidden state in the topbar indicator; `fa-expand` / `fa-compress` — fullscreen toggle on a share tile (swapped on `fullscreenchange`); `fa-xmark` — close the share overlay.

## 8. Responsive behavior

Use the existing Tailwind breakpoints. The shared toolbar responsive breakpoint is `591.98px`; other mobile behavior uses `699.98px` and `window.wkMobileMedia` instead of hardcoding another threshold.

On mobile:

- preserve access to all actions;
- prefer shorter labels or icon-only controls with accessible labels before hiding anything;
- in the shared toolbar, keep the search group flexible (`flex: 1 1 0`, `min-width: 1rem`) above `591.98px`, and move it to a full-width row above the filter and List / Grid button row below `591.98px`;
- keep the filter and List / Grid buttons together in their row; do not implement a module-specific ordering;
- keep list items compact while allowing grid cards to show more information.

## 9. Introducing a genuinely new pattern

A new component is justified only when an existing shared component cannot represent the requirement without harming clarity or accessibility.

When introducing one:

1. implement it in the shared Tailwind pipeline (`tailwind.css`, and `tailwind.config.js` safelist if needed);
2. document its visual and semantic rules in `docs/UI_STANDARDS.html`;
3. update `docs/TAILWIND_UI_GUIDE.md` when the change affects migration scope or remaining work;
4. document the usage and constraints here;
5. add focused regression tests when the component has interaction or accessibility behavior.

Do not add a new component only to avoid adapting an existing shared pattern.

## 10. Verification

Use the repository `.venv` for all Python commands. Do not use system `python`, `pytest` or `ruff` aliases.

### Documentation-only change

Review the Markdown, links and diff. No application test suite is needed.

### Template, CSS or JavaScript change

```powershell
npm run build:css
.venv\Scripts\python.exe scripts\regression_scan.py
.venv\Scripts\python.exe scripts\ui_guard.py
```

For a broad UI change, also run:

```powershell
.venv\Scripts\python.exe scripts\ui_guard.py --all --strict
```

## 11. Current edit-flow baseline

The edit-flow review covers Board, Bookkeeping, Events, Tasks, Surveys, Voting, citizen profile/settings and group settings. Durable authorization exceptions and redirect rules are recorded in [`SECURITY_EXCEPTIONS.md`](SECURITY_EXCEPTIONS.md); parameter-proposal snapshot and logo semantics are documented in [`Glosowanie_nad_parametrami_systemu-dla_developerow.md`](Glosowanie_nad_parametrami_systemu-dla_developerow.md). This section records only the UI baseline:

- all inventoried edit surfaces use the shared `tw-*` page/card/form patterns or a documented domain-specific component;
- focused and integration tests cover the reviewed GET, successful POST and validation-error paths, including profile errors, Board uploads, category APIs and modal argument editing;
- edit endpoints have focused access tests for their accepted authenticated scope, anonymous requests and denied users where applicable;
- the shared category manager has disabled states, network-error handling, focus/ARIA support and API tests;
- run the repository verification scripts for current test counts; avoid keeping a stale numerical test-count snapshot here;
- Playwright uses a dedicated E2E account from the ignored `.env.local` file and must never use administrator, developer or personal accounts.

Error channels are intentionally split by interaction type. Full-page Django forms preserve submitted values and render field errors before the established redirect-on-success flow. Contextual modals and asynchronous controls use `window.apiFetch`, structured JSON responses and in-place error presentation. This is an intentional UI architecture decision, not an unfinished migration.

When a future UI change affects an inventoried edit flow, update this baseline only when the behavior, test coverage or accepted exception actually changes; do not recreate a separate audit document for routine maintenance.

### Django, Python or static-file change

```powershell
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe manage.py collectstatic --noinput --dry-run
```

Run focused pytest tests for the affected behavior. For JavaScript changes, run:

```powershell
npm test -- --runInBand
```

### Full verification

When the change is broad or the full application suite is required, use:

```powershell
.venv\Scripts\python.exe scripts\run_tests.py
```

The full runner verifies Ruff, regression scanning, Tailwind freshness, Django checks, collectstatic, pytest, Jest and Playwright. It may prepare `.env` and run `collectstatic --clear`; do not use it when those side effects are not acceptable.

## 11. When a guard blocks the change

1. Read the `ui_guard.py` output.
2. Fix issues in the template, CSS or JavaScript rather than bypassing the guard.
3. If the pattern is genuinely new, update `UI_STANDARDS.html`, the Tailwind safelist and the migration plan when applicable, then rerun the guard.
4. Add a class to `ALLOWED_NON_TW_CLASSES` only when it is an intentional, documented legacy or third-party hook.

## 12. Chat dictation

The TinyASR control may attach only to the ordinary chat composer (`#message-input`) or a writable embedded composer inside `.tw-ec-wrapper`; other application fields must never expose it. Show the round microphone button inside the focused composer's upper-right corner and reserve text padding beneath it. The control preserves selection when inserting plain text and dispatches a bubbling `input` event for draft/rich-text synchronization and counters. TinyASR runs in a worker, requires explicit microphone intent and a secure context, and downloads version-pinned WASM/model assets on first use; captured audio must never be uploaded. Keep its listener global and selector-gated rather than coupling it to chat mount/unmount listeners; chat and embedded-chat lifecycle remain owned by their existing modules.

## 13. Definition of done

A UI change is ready when:

- it uses an existing shared pattern or documents a justified new one;
- list/grid, detail and form pages follow their respective structures;
- all new classes use the shared `tw-*` pipeline;
- keyboard, screen-reader and localization requirements are covered;
- JavaScript initialization is shared and idempotent;
- focused tests and the relevant UI guards pass;
- generated files were regenerated by their tools, not edited manually;
- unrelated working-tree changes and `docs/TODO.md` were left untouched.
