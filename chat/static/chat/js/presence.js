import { getSharedWebSocket } from './websocket-manager.js';

const HEARTBEAT_INTERVAL_MS = 15 * 60 * 1000;
const ACTIVITY_THROTTLE_MS = 5 * 60 * 1000;

function formatPresenceTimestamp(timestamp) {
    if (!timestamp) return '';
    const date = new Date(timestamp);
    if (Number.isNaN(date.getTime())) return '';
    const pad = (value) => String(value).padStart(2, '0');
    return `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function relativePresenceTime(timestamp) {
    const date = new Date(timestamp || '');
    if (Number.isNaN(date.getTime())) return '';
    const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
    const labels = window.WK_PRESENCE_I18N || {};
    const interpolate = (label, value) => (label || '').replace('%s', String(value));
    if (seconds < 60) return labels.now || 'Active now';
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return interpolate(minutes === 1 ? labels.minuteOne : labels.minutes, minutes);
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return interpolate(hours === 1 ? labels.hourOne : labels.hours, hours);
    const dateLabel = formatPresenceTimestamp(timestamp);
    const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000);
    if (date.toDateString() === yesterday.toDateString()) return interpolate(labels.yesterday, dateLabel.slice(-5));
    const days = Math.floor(hours / 24);
    if (days < 7) return interpolate(labels.days, days);
    return interpolate(labels.onDate, dateLabel);
}

function initializePresence() {
    const websocket = getSharedWebSocket();
    let lastActivitySentAt = 0;
    const presencePopovers = new Map();

    const closePresencePopovers = (except = null) => {
        presencePopovers.forEach((popover, element) => {
            if (element !== except) popover.hide();
        });
    };

    const presenceTitle = (status, source, timestamp) => {
        const labels = window.WK_PRESENCE_I18N || {};
        const statusLabel = labels.statusLabels?.[status] || status || '';
        const sourceLabel = labels.sourceLabels?.[source] || source || '';
        const relative = relativePresenceTime(timestamp);
        return [statusLabel, sourceLabel, relative].filter(Boolean).join(' / ');
    };

    const relativeTitle = (element) => {
        const relative = relativePresenceTime(element.dataset.presenceTimestamp);
        if (!relative) return element.getAttribute('title') || '';
        const current = element.getAttribute('title') || '';
        const separator = current.lastIndexOf(' / ');
        return separator >= 0 ? `${current.slice(0, separator)} / ${relative}` : relative;
    };

    const updatePresenceTitle = (element) => {
        const title = relativeTitle(element);
        if (!title) return;
        element.setAttribute('title', title);
        element.dataset.twTitle = title;
        const popover = presencePopovers.get(element);
        if (popover) popover.setContent({ '.tw-popover-header': title });
    };

    const initializePresencePopovers = () => {
        if (typeof window.TwPopover === 'undefined') return;
        document.querySelectorAll('[data-presence-user-id]').forEach((element) => {
            if (presencePopovers.has(element)) return;
            const initialTitle = relativeTitle(element) || presenceTitle(element.dataset.presenceStatus, element.dataset.presenceSource, element.dataset.presenceTimestamp);
            element.setAttribute('title', initialTitle);
            element.dataset.twTitle = initialTitle;
            const popover = new window.TwPopover(element, { trigger: 'manual', placement: 'top', title: initialTitle });
            const toggle = (event) => {
                event.preventDefault();
                event.stopPropagation();
                closePresencePopovers(element);
                popover.toggle();
            };
            element.setAttribute('role', 'button');
            element.setAttribute('tabindex', '0');
            element.addEventListener('click', toggle);
            element.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' || event.key === ' ') toggle(event);
            });
            presencePopovers.set(element, popover);
        });
    };

    document.addEventListener('click', () => closePresencePopovers());

    const sendActivity = () => {
        const now = Date.now();
        if (!websocket.isOpen() || now - lastActivitySentAt < ACTIVITY_THROTTLE_MS) return;
        lastActivitySentAt = now;
        websocket.sendJson({ command: 'presence-heartbeat' });
    };

    const refreshPresenceStatuses = () => {
        initializePresencePopovers();
        const now = Date.now();
        document.querySelectorAll('[data-presence-user-id]').forEach((element) => {
            const timestamp = Date.parse(element.dataset.presenceTimestamp || '');
            const greenMinutes = Number(element.dataset.presenceGreenMinutes);
            const yellowDays = Number(element.dataset.presenceYellowDays);
            let status = 'red';
            if (Number.isFinite(timestamp) && now - timestamp <= greenMinutes * 60 * 1000) {
                status = 'green';
            } else if (Number.isFinite(timestamp) && now - timestamp <= yellowDays * 24 * 60 * 60 * 1000) {
                status = 'yellow';
            }
            element.dataset.presenceStatus = status;
            element.classList.remove('tw-presence-green', 'tw-presence-yellow', 'tw-presence-red');
            element.classList.add(`tw-presence-${status}`);
            updatePresenceTitle(element);
        });
    };
    document.addEventListener('wk:page-content-loaded', refreshPresenceStatuses);

    const handlePresenceMessage = (data) => {
        const presence = data.presence_update;
        if (!presence) return;
        document.querySelectorAll(`[data-presence-user-id="${presence.user_id}"]`).forEach((element) => {
            element.dataset.presenceStatus = presence.status;
            element.dataset.presenceSource = presence.source;
            element.dataset.presenceTimestamp = presence.timestamp || '';
            element.classList.remove('tw-presence-green', 'tw-presence-yellow', 'tw-presence-red');
            element.classList.add(`tw-presence-${presence.status}`);
            const title = presenceTitle(presence.status, presence.source, presence.timestamp);
            element.setAttribute('title', title);
            element.dataset.twTitle = title;
            const popover = presencePopovers.get(element);
            if (popover) popover.setContent({ '.tw-popover-header': title });
        });
        document.dispatchEvent(new CustomEvent('wk:presence-update', { detail: presence }));
    };

    websocket.subscribeMessages((data) => {
        handlePresenceMessage(data);
        if (!data.presence_update && !data.citizens_audio_room_state) sendActivity();
    });
    websocket.subscribeConnection({ onOpen: sendActivity });
    window.addEventListener('click', sendActivity, { passive: true, capture: true });
    window.addEventListener('input', sendActivity, { passive: true, capture: true });
    window.setInterval(sendActivity, HEARTBEAT_INTERVAL_MS);
    window.setInterval(refreshPresenceStatuses, 60 * 1000);
    refreshPresenceStatuses();
}

function initializeCitizensAudioPresence() {
    const citizensLink = document.querySelector('[data-audio-presence-url]');
    const indicator = document.getElementById('citizens-audio-sidebar-indicator');
    if (!citizensLink || !indicator) return;

    let inFlight = false;
    const publishFloor = (floor) => {
        if (!floor || typeof floor !== 'object' || Array.isArray(floor)) return;
        const speakerKey = typeof floor.speaker_key === 'string' && /^[a-f0-9]{32}$/.test(floor.speaker_key) ? floor.speaker_key : '';
        const expiresInMs = Number.isInteger(floor.expires_in_ms) ? Math.max(0, floor.expires_in_ms) : 0;
        const updatedAt = Number.isFinite(floor.updated_at) ? Math.max(0, floor.updated_at) : 0;
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-floor', {detail: {speaker_key: speakerKey, expires_in_ms: expiresInMs, updated_at: updatedAt}}));
    };
    const publishPresence = (keys, microphoneStates, qualities = {}, roomActive = null, readyAccountCount = 0) => {
        window.wkCitizensAudioPresenceKeys = keys;
        window.wkCitizensAudioMicrophoneStates = microphoneStates;
        window.wkCitizensAudioQualities = qualities;
        const detail = {presenceKeys: keys, microphoneStates, qualities, ready_account_count: readyAccountCount};
        if (typeof roomActive === 'boolean') detail.room_active = roomActive;
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-presence', {detail}));
    };
    const refresh = async () => {
        if (document.hidden || inFlight) return;
        inFlight = true;
        try {
            const response = await fetch(citizensLink.dataset.audioPresenceUrl, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {Accept: 'application/json'},
            });
            if (!response.ok) return;
            const data = await response.json();
            const presenceKeys = Array.isArray(data.presence_keys)
                ? data.presence_keys.filter((key) => typeof key === 'string' && /^[a-f0-9]{32}$/.test(key))
                : [];
            const validKeys = new Set(presenceKeys);
            const microphoneStates = {};
            if (data.microphone_states && typeof data.microphone_states === 'object' && !Array.isArray(data.microphone_states)) {
                Object.entries(data.microphone_states).forEach(([key, enabled]) => {
                    if (validKeys.has(key) && typeof enabled === 'boolean') microphoneStates[key] = enabled;
                });
            }
            const qualities = {};
            if (data.qualities && typeof data.qualities === 'object' && !Array.isArray(data.qualities)) {
                Object.entries(data.qualities).forEach(([key, quality]) => {
                    if (validKeys.has(key) && ['excellent', 'good', 'poor', 'lost'].includes(quality)) qualities[key] = quality;
                });
            }
            publishFloor(data.floor);
            publishPresence(presenceKeys, microphoneStates, qualities, data.room_active, Number.isInteger(data.ready_account_count) ? data.ready_account_count : 0);
            if (typeof data.present === 'boolean') {
                indicator.classList.toggle('tw-d-none', !data.present);
            } else {
                indicator.classList.add('tw-d-none');
            }
        } catch (_) {
        } finally {
            inFlight = false;
        }
    };

    getSharedWebSocket().subscribeMessages((data) => {
        if (data.citizens_audio_floor) publishFloor(data.citizens_audio_floor);
        const state = data.citizens_audio_room_state;
        if (typeof state?.room_active !== 'boolean') return;
        document.dispatchEvent(new CustomEvent('wk:citizens-audio-room-state', {detail: state}));
        refresh();
    });

    refresh();
    window.setInterval(refresh, 5000);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) refresh();
    });
}

window.wkOnReady(() => {
    initializePresence();
    initializeCitizensAudioPresence();
});
