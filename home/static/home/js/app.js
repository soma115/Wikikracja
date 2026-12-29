/**
 * Global application entry point.
 * Feature implementations live in focused modules; this module only defines
 * their load order for the persistent, boost-navigated document.
 */
import './htmx-navigation.js';
import './search-focus-restore.js';
import './shift-range-checkboxes.js';
import './link-titles.js';
import './responsive-controls.js';
import './exclusive-inputs.js';
import './activity-feed-actions.js';
import './expandable-toggle.js';
import './list-navigation.js';
import './sidebar-controls.js';
import './countdowns.js';
import './progress-indicators.js';
import './chip-filters.js';
import './topbar-subtitle.js';
import './notification-permission-banner.js';
import './topbar-search.js';
import './theme.js';
import './quick-links.js';
import './activity-feed-layout.js';
import './file-size-validation.js';
import './dictation.js';

// Argument form toggles (voting details) are handled by the shared
// `data-tw-toggle="collapse"` component (common/js/tw-collapse.js);
// `data-tw-autofocus` on the target focuses its first field on open.
