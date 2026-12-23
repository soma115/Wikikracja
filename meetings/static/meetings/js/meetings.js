/**
 * @file
 * Meetings page: current-topic card and topic switching. The shared topic state
 * arrives over the singleton chat WebSocket (`meeting_topic_state` messages)
 * and is re-fetched over REST on page mount, so every participant sees the same
 * discussed activity without reloading. Switching is limited to voice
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
            if (button && isCurrent) button.disabled = true;
        });
    };

    const renderPermissions = () => {
        const page = getPage();
        if (!page) return;
        page.querySelectorAll('[data-meeting-topic-set]').forEach((button) => {
            const row = button.closest('[data-meeting-topic-candidate]');
            const isCurrent = Boolean(lastTopic) && row && Number(row.dataset.taskId) === lastTopic.task_id;
            button.disabled = !canChange || isCurrent;
        });
        const hint = page.querySelector('[data-meeting-topic-permission-hint]');
        if (hint) hint.classList.toggle('tw-d-none', canChange);
    };

    const applyState = (data) => {
        if (!data || typeof data !== 'object') return;
        if (typeof data.can_change === 'boolean') canChange = data.can_change;
        if ('topic' in data) {
            const topic = data.topic;
            if (topic && typeof topic.version === 'number') {
                // Stale broadcasts arrive out of order — last write wins.
                if (topic.version < lastVersion) return;
                lastVersion = topic.version;
            }
            lastTopic = topic || null;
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

    document.addEventListener('click', async (event) => {
        const button = event.target.closest('[data-meeting-topic-set]');
        if (!button || button.disabled) return;
        const taskId = Number(button.dataset.taskId);
        if (!Number.isInteger(taskId) || taskId <= 0) return;
        event.preventDefault();
        button.disabled = true;
        try {
            const response = await fetch(setUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                },
                body: JSON.stringify({task_id: taskId}),
            });
            if (response.ok) {
                applyState(await response.json());
            } else {
                // 403/400 — participation lost or activity left realization; resync.
                void fetchState();
            }
        } catch (_) {
            renderPermissions();
        }
    });

    document.addEventListener('wk:citizens-audio-join-state', () => {
        // Participation decides `can_change` — refetch instead of guessing locally.
        if (getPage()) void fetchState();
    });

    document.addEventListener('wk:page-content-loaded', () => {
        if (!getPage()) return;
        renderTopic();
        renderPermissions();
        void fetchState();
    });

    getSharedWebSocket().subscribeMessages((data) => {
        if (data && 'meeting_topic_state' in data) applyState(data.meeting_topic_state);
    });

    if (getPage()) void fetchState();
}

window.wkOnReady(initializeMeetings);
