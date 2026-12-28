/**
 * @file
 * Meetings page: current-topic card, topic switching and the voice
 * participants panel. The shared topic state
 * arrives over the singleton chat WebSocket (`meeting_topic_state` messages)
 * and is re-fetched over REST on page mount, so every participant sees the same
 * discussed activity without reloading. The participants panel re-fetches over
 * REST whenever the global presence poller publishes `wk:citizens-audio-presence`
 * or floor events — server-side display names never ride the realtime broadcast,
 * which stays pseudonymized by contract. Switching is limited to voice
 * participants — the server enforces it, this module only reflects `can_change`
 * in the UI.
 *
 * Lifecycle: this ES module evaluates once (modules are not re-evaluated after
 * hx-boost swaps), so all DOM access is lazy and re-synced on
 * `wk:page-content-loaded`. When the meetings page is not present the module
 * only tracks the last known state, ready to render it on the next mount.
 */

import { getSharedWebSocket } from '../../chat/js/websocket-manager.js';

function getCsrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
}

function initializeMeetings() {
    const configScript = document.querySelector('script[data-topic-state-url]');
    if (!configScript || window.wkMeetingsInitialized) return;
    window.wkMeetingsInitialized = true;

    const stateUrl = configScript.dataset.topicStateUrl;
    const setUrl = configScript.dataset.topicSetUrl;
    const clearUrl = configScript.dataset.topicClearUrl;

    let lastVersion = 0;
    let lastTopic = null;
    let canChange = false;

    const getPage = () => document.querySelector('[data-meetings-page]');

    const formatSetAt = (iso) => {
        if (!iso) return '';
        const date = new Date(iso);
        return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
    };

    const renderTopic = () => {
        const page = getPage();
        if (!page) return;
        const empty = page.querySelector('[data-meeting-topic-empty]');
        const current = page.querySelector('[data-meeting-topic-current]');
        if (empty) empty.classList.toggle('tw-d-none', Boolean(lastTopic));
        if (current) current.classList.toggle('tw-d-none', !lastTopic);
        if (lastTopic) {
            const link = page.querySelector('[data-meeting-topic-link]');
            const title = page.querySelector('[data-meeting-topic-title]');
            const setBy = page.querySelector('[data-meeting-topic-set-by]');
            const setAt = page.querySelector('[data-meeting-topic-set-at]');
            if (link && lastTopic.url) link.setAttribute('href', lastTopic.url);
            // Titles and display names are user-controlled input — textContent only.
            if (title) title.textContent = lastTopic.title || '';
            if (setBy) setBy.textContent = lastTopic.set_by_display_name || '';
            if (setAt) setAt.textContent = formatSetAt(lastTopic.set_at);
        }
        page.querySelectorAll('[data-meeting-topic-candidate]').forEach((row) => {
            const isCurrent = Boolean(lastTopic) && Number(row.dataset.taskId) === lastTopic.task_id;
            row.classList.toggle('tw-meeting-topic-active', isCurrent);
            const button = row.querySelector('[data-meeting-topic-set]');
            if (button) {
                const label = isCurrent ? button.dataset.labelClear : button.dataset.labelSet;
                const labelNode = button.querySelector('[data-meeting-topic-button-label]');
                const icon = button.querySelector('[data-meeting-topic-button-icon]');
                if (labelNode && label) labelNode.textContent = label;
                if (label) {
                    button.title = label;
                    button.setAttribute('aria-label', label);
                }
                button.classList.toggle('tw-btn-primary', !isCurrent);
                button.classList.toggle('tw-btn-outline-secondary', isCurrent);
                if (icon) {
                    icon.classList.toggle('fa-microphone-lines', !isCurrent);
                    icon.classList.toggle('fa-xmark', isCurrent);
                }
            }
        });
    };

    const renderPermissions = () => {
        const page = getPage();
        if (!page) return;
        page.querySelectorAll('[data-meeting-topic-set]').forEach((button) => {
            button.disabled = !canChange;
        });
        const hint = page.querySelector('[data-meeting-topic-permission-hint]');
        if (hint) hint.classList.toggle('tw-d-none', canChange);
    };

    const applyState = (data) => {
        if (!data || typeof data !== 'object') return;
        const version = Number.isInteger(data.version) ? data.version : data.topic?.version;
        if (Number.isInteger(version)) {
            if (version < lastVersion) return;
            lastVersion = version;
        }
        if (typeof data.can_change === 'boolean') canChange = data.can_change;
        if ('topic' in data) {
            lastTopic = data.topic || null;
        }
        renderTopic();
        renderPermissions();
    };

    const fetchState = async () => {
        try {
            const response = await fetch(stateUrl, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {Accept: 'application/json'},
            });
            if (response.ok) applyState(await response.json());
        } catch (_) {
        }
    };

    const postTopicUpdate = async (url, payload) => {
        try {
            const response = await fetch(url, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                },
                body: JSON.stringify(payload),
            });
            if (response.ok) applyState(await response.json());
            else void fetchState();
        } catch (_) {
            renderPermissions();
        }
    };

    document.addEventListener('click', async (event) => {
        const button = event.target.closest('[data-meeting-topic-set]');
        if (!button || button.disabled) return;
        const taskId = Number(button.dataset.taskId);
        if (!Number.isInteger(taskId) || taskId <= 0) return;
        event.preventDefault();
        button.disabled = true;
        const isCurrent = Boolean(lastTopic) && taskId === lastTopic.task_id;
        await postTopicUpdate(isCurrent ? clearUrl : setUrl, isCurrent ? {} : {task_id: taskId});
    });

    document.addEventListener('wk:citizens-audio-join-state', () => {
        // Participation decides `can_change` — refetch instead of guessing locally.
        if (getPage()) void fetchState();
        scheduleParticipantsRefresh();
    });

    document.addEventListener('wk:page-content-loaded', () => {
        if (!getPage()) return;
        renderTopic();
        renderPermissions();
        void fetchState();
        void fetchParticipants();
    });

    // ── Voice participants panel ─────────────────────────────
    const getCard = () => document.querySelector('[data-meeting-participants-card]');
    let participantsInFlight = false;
    let participantsRefreshTimer = null;

    const participantLabels = () => {
        const card = getCard();
        if (!card) return {};
        return {
            you: card.dataset.labelYou || '',
            floor: card.dataset.labelFloor || '',
            micOn: card.dataset.labelMicOn || '',
            micOff: card.dataset.labelMicOff || '',
            micBlocked: card.dataset.labelMicBlocked || '',
        };
    };

    const micVisual = (participant, floorActive, labels) => {
        if (participant.is_floor) return {icon: 'fa-microphone-lines', color: 'tw-text-success', title: labels.floor};
        if (floorActive && participant.microphone_enabled) return {icon: 'fa-microphone-lines-slash', color: 'tw-text-warning', title: labels.micBlocked};
        if (participant.microphone_enabled) return {icon: 'fa-microphone', color: 'tw-text-success', title: labels.micOn};
        return {icon: 'fa-microphone-slash', color: 'tw-text-muted', title: labels.micOff};
    };

    const buildParticipantRow = (participant, floorActive, labels) => {
        const visual = micVisual(participant, floorActive, labels);
        const row = document.createElement('li');
        row.className = 'tw-flex tw-items-center tw-gap-2 tw-px-2 tw-py-1 tw-rounded';
        if (participant.is_floor) row.classList.add('tw-meeting-participant-floor');
        const icon = document.createElement('i');
        icon.className = `fas ${visual.icon} ${visual.color} tw-flex-none`;
        icon.setAttribute('aria-hidden', 'true');
        icon.setAttribute('title', visual.title);
        row.appendChild(icon);
        // Display names are user-controlled input — textContent only.
        const name = document.createElement('span');
        name.className = 'tw-truncate tw-min-w-0 tw-flex-1';
        name.textContent = participant.display_name || '';
        name.setAttribute('title', visual.title);
        row.appendChild(name);
        if (participant.is_self && labels.you) {
            const you = document.createElement('span');
            you.className = 'tw-text-muted tw-text-sm tw-flex-none';
            you.textContent = `(${labels.you})`;
            row.appendChild(you);
        }
        if (participant.is_floor && labels.floor) {
            const badge = document.createElement('span');
            badge.className = 'tw-badge tw-badge-approved tw-flex-none';
            badge.textContent = labels.floor;
            row.appendChild(badge);
        }
        return row;
    };

    const renderParticipants = (participants) => {
        const card = getCard();
        if (!card) return;
        const list = card.querySelector('[data-meeting-participants]');
        const empty = card.querySelector('[data-meeting-participants-empty]');
        if (!list) return;
        const valid = Array.isArray(participants) ? participants.filter((p) => p && typeof p.display_name === 'string') : [];
        if (empty) empty.classList.toggle('tw-d-none', valid.length > 0);
        list.replaceChildren();
        const floorActive = valid.some((p) => p.is_floor === true);
        const labels = participantLabels();
        valid.forEach((participant) => list.appendChild(buildParticipantRow(participant, floorActive, labels)));
    };

    const fetchParticipants = async () => {
        const card = getCard();
        if (!card || participantsInFlight || document.hidden) return;
        participantsInFlight = true;
        try {
            const response = await fetch(card.dataset.presenceUrl, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {Accept: 'application/json'},
            });
            if (response.ok) {
                const data = await response.json();
                renderParticipants(data.participants);
            }
        } catch (_) {
        } finally {
            participantsInFlight = false;
        }
    };

    // The global presence poller publishes these events every few seconds and on
    // every websocket state change; coalesce bursts into a single REST refetch.
    const scheduleParticipantsRefresh = () => {
        if (!getCard() || participantsRefreshTimer) return;
        participantsRefreshTimer = window.setTimeout(() => {
            participantsRefreshTimer = null;
            void fetchParticipants();
        }, 350);
    };

    document.addEventListener('wk:citizens-audio-presence', scheduleParticipantsRefresh);
    document.addEventListener('wk:citizens-audio-floor', (event) => {
        scheduleParticipantsRefresh();
        // Floor release has no broadcast — the claim simply expires after its grace
        // period. Re-fetch once just after the announced expiry so the badge clears
        // promptly instead of waiting for the next presence poll.
        const expiresInMs = event.detail && event.detail.expires_in_ms;
        if (Number.isInteger(expiresInMs) && expiresInMs > 0 && expiresInMs < 30000) {
            window.setTimeout(scheduleParticipantsRefresh, expiresInMs + 600);
        }
    });

    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && getCard()) void fetchParticipants();
    });

    getSharedWebSocket().subscribeMessages((data) => {
        if (data && 'meeting_topic_state' in data) applyState(data.meeting_topic_state);
    });

    if (getPage()) {
        void fetchState();
        void fetchParticipants();
    }
}

window.wkOnReady(initializeMeetings);
