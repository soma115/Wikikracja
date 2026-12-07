window.wkOnReady(function () {
    if (window.wkCitizensListControllerInitialized) {
        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
        return;
    }
    window.wkCitizensListControllerInitialized = true;

    const initializeAudioRoom = () => {
        const configButton = document.getElementById('global-citizens-audio-mute');
        const tracksContainer = document.getElementById('citizens-audio-tracks');
        if (!configButton || !tracksContainer || window.wkCitizensAudioRoomInitialized) return;
        window.wkCitizensAudioRoomInitialized = true;

        const getMuteButtons = () => Array.from(document.querySelectorAll('[data-citizens-audio-mute]'));
        const getParticipantPresenceKey = (participant) =>
            /^citizens-audio-([a-f0-9]{32})-/.exec(participant?.identity || '')?.[1] || '';

        const preferenceKey = `wikikracja:citizens-audio:muted:${document.documentElement.dataset.userId || 'anonymous'}`;
        const readMutedPreference = () => {
            try {
                const stored = window.localStorage.getItem(preferenceKey);
                if (stored === 'true') return true;
                if (stored === 'false') return false;
            } catch (_) {
            }
            return null;
        };
        let requestedMuted = readMutedPreference() ?? true;
        let room;
        let muted = true;
        let connecting = false;
        let currentPresenceKey = '';
        let liveKitSdkPromise;
        let retryTimer;
        let retryDelayMs = 1000;
        let leavingPage = false;
        const pendingAudio = new WeakSet();

        const setMicrophoneState = (isMuted) => {
            muted = isMuted;
            const label = muted ? configButton.dataset.labelOff : configButton.dataset.labelOn;
            getMuteButtons().forEach((button) => {
                const labelElement = button.querySelector('[data-microphone-label]');
                if (labelElement) labelElement.textContent = label;
                button.setAttribute('aria-label', label);
                button.setAttribute('title', label);
                button.setAttribute('aria-pressed', String(!muted));
                button.classList.toggle('tw-btn-danger', muted);
                button.classList.toggle('tw-btn-success', !muted);
                button.querySelector('[data-microphone-on]')?.classList.toggle('tw-d-none', muted);
                button.querySelector('[data-microphone-off]')?.classList.toggle('tw-d-none', !muted);
            });
        };

        const setControlsDisabled = (disabled) => {
            getMuteButtons().forEach((button) => {
                button.disabled = disabled;
            });
        };

        const saveMutedPreference = (isMuted) => {
            try {
                window.localStorage.setItem(preferenceKey, String(isMuted));
            } catch (_) {
            }
        };

        const postMutedPreference = async (isMuted, initialize = false) => {
            const response = await window.apiFetch(configButton.dataset.preferenceUrl, {
                method: 'POST',
                body: {muted: isMuted, initialize},
            });
            if (!response.ok) throw new Error('Audio preference could not be saved.');
            const result = await response.json();
            if (typeof result.muted !== 'boolean') throw new Error('Audio preference response was invalid.');
            return result;
        };

        const resolveMutedPreference = async (state) => {
            if (state.preference_configured === true && typeof state.muted === 'boolean') return state.muted;
            const legacyPreference = readMutedPreference();
            if (legacyPreference === null) return true;
            try {
                const saved = await postMutedPreference(legacyPreference, true);
                return saved.muted;
            } catch (_) {
                return legacyPreference;
            }
        };

        const applyMutedPreference = async (isMuted) => {
            if (typeof isMuted !== 'boolean') return;
            requestedMuted = isMuted;
            saveMutedPreference(isMuted);
            if (room?.state !== 'connected') {
                setMicrophoneState(true);
                return;
            }
            try {
                if (muted !== isMuted) await room.localParticipant.setMicrophoneEnabled(!isMuted);
                setMicrophoneState(isMuted);
            } catch (_) {
                setMicrophoneState(true);
            }
        };

        const syncMutedPreference = async () => {
            try {
                const response = await fetch(configButton.dataset.preferenceUrl, {
                    credentials: 'same-origin',
                    cache: 'no-store',
                    headers: {Accept: 'application/json'},
                });
                if (!response.ok) return;
                const state = await response.json();
                await applyMutedPreference(await resolveMutedPreference(state));
            } catch (_) {
            }
        };

        const updatePresence = () => {
            const listenerUserIds = new Set();
            if (room) {
                room.remoteParticipants.forEach((participant) => {
                    const presenceKey = getParticipantPresenceKey(participant);
                    if (presenceKey && presenceKey !== currentPresenceKey) listenerUserIds.add(presenceKey);
                });
            }
            document.querySelectorAll('[data-voice-listener-key]').forEach((marker) => {
                marker.classList.toggle('tw-d-none', !listenerUserIds.has(marker.dataset.voiceListenerKey));
            });
            getMuteButtons().forEach((button) => {
                button.classList.toggle('tw-animate-pulse', listenerUserIds.size > 0);
            });
        };

        const scheduleReconnect = () => {
            if (leavingPage || retryTimer) return;
            retryTimer = window.setTimeout(() => {
                retryTimer = null;
                connect();
            }, retryDelayMs);
            retryDelayMs = Math.min(retryDelayMs * 2, 30000);
        };

        const playAudio = (audio) => {
            if (!audio.isConnected || !audio.paused || pendingAudio.has(audio)) return;
            let playback;
            try {
                playback = audio.play();
            } catch (_) {
                return;
            }
            if (!playback || typeof playback.then !== 'function') return;
            pendingAudio.add(audio);
            playback.then(
                () => pendingAudio.delete(audio),
                () => pendingAudio.delete(audio),
            );
        };

        const retryAudioPlayback = () => {
            tracksContainer.querySelectorAll('audio').forEach(playAudio);
        };

        const loadLiveKitSdk = () => {
            if (window.LivekitClient) return Promise.resolve(window.LivekitClient);
            if (liveKitSdkPromise) return liveKitSdkPromise;

            liveKitSdkPromise = new Promise((resolve, reject) => {
                const script = document.createElement('script');
                script.src = configButton.dataset.sdkUrl;
                script.crossOrigin = 'anonymous';
                script.referrerPolicy = 'no-referrer';
                script.onload = () => {
                    if (window.LivekitClient) {
                        resolve(window.LivekitClient);
                        return;
                    }
                    script.remove();
                    liveKitSdkPromise = null;
                    reject(new Error('LiveKit SDK did not load.'));
                };
                script.onerror = () => {
                    script.remove();
                    liveKitSdkPromise = null;
                    reject(new Error('LiveKit SDK could not be loaded.'));
                };
                document.head.appendChild(script);
            });
            return liveKitSdkPromise;
        };

        const connect = async () => {
            if (leavingPage || connecting || room?.state === 'connected') return;
            connecting = true;
            setControlsDisabled(true);

            try {
                const response = await fetch(configButton.dataset.tokenUrl, {
                    credentials: 'same-origin',
                    cache: 'no-store',
                    headers: {Accept: 'application/json'},
                });
                if (!response.ok) throw new Error('Voice token is unavailable.');

                const credentials = await response.json();
                requestedMuted = await resolveMutedPreference(credentials);
                saveMutedPreference(requestedMuted);
                currentPresenceKey = /^[a-f0-9]{32}$/.test(credentials.presence_key || '') ? credentials.presence_key : '';
                const sdk = await loadLiveKitSdk();
                room = new sdk.Room();
                room
                    .on(sdk.RoomEvent.TrackSubscribed, (track, _publication, participant) => {
                        const participantPresenceKey = getParticipantPresenceKey(participant);
                        if (track.kind !== 'audio' || (currentPresenceKey && participantPresenceKey === currentPresenceKey)) return;
                        const attached = track.attach();
                        const elements = Array.isArray(attached) ? attached : [attached];
                        elements.forEach((audio) => {
                            audio.autoplay = true;
                            audio.setAttribute('playsinline', '');
                            tracksContainer.appendChild(audio);
                            playAudio(audio);
                        });
                    })
                    .on(sdk.RoomEvent.TrackUnsubscribed, (track) => {
                        track.detach().forEach((audio) => {
                            pendingAudio.delete(audio);
                            audio.remove();
                        });
                    })
                    .on(sdk.RoomEvent.ParticipantConnected, updatePresence)
                    .on(sdk.RoomEvent.ParticipantDisconnected, updatePresence)
                    .on(sdk.RoomEvent.Disconnected, () => {
                        setControlsDisabled(true);
                        setMicrophoneState(true);
                        updatePresence();
                        scheduleReconnect();
                    });

                await room.connect(credentials.url, credentials.token);
                window.clearTimeout(retryTimer);
                retryTimer = null;
                retryDelayMs = 1000;
                setControlsDisabled(false);
                updatePresence();
                try {
                    await room.localParticipant.setMicrophoneEnabled(!requestedMuted);
                    setMicrophoneState(requestedMuted);
                } catch (_) {
                    setMicrophoneState(true);
                }
            } catch (_) {
                if (room) {
                    room.disconnect();
                    room = null;
                }
                setMicrophoneState(true);
                updatePresence();
                scheduleReconnect();
            } finally {
                connecting = false;
            }
        };

        document.addEventListener('click', async (event) => {
            const muteButton = event.target.closest('[data-citizens-audio-mute]');
            if (!muteButton || !room || muteButton.disabled) return;
            const nextMuted = !requestedMuted;
            setControlsDisabled(true);
            try {
                if (nextMuted) await applyMutedPreference(true);
                const state = await postMutedPreference(nextMuted);
                await applyMutedPreference(state.muted);
            } catch (_) {
                if (nextMuted) await applyMutedPreference(true);
            } finally {
                setControlsDisabled(room?.state !== 'connected');
            }
        });

        document.addEventListener('wk:citizens-audio-mute', (event) => {
            void applyMutedPreference(event.detail);
        });
        document.addEventListener('wk:shared-websocket-open', () => {
            void syncMutedPreference();
        });

        window.addEventListener('pagehide', () => {
            leavingPage = true;
            window.clearTimeout(retryTimer);
            retryTimer = null;
            room?.disconnect();
        });
        window.addEventListener('pageshow', (event) => {
            if (!event.persisted) return;
            leavingPage = false;
            if (room?.state !== 'connected') connect();
        });
        window.addEventListener('online', () => {
            if (room?.state === 'connected' || leavingPage) return;
            window.clearTimeout(retryTimer);
            retryTimer = null;
            retryDelayMs = 1000;
            scheduleReconnect();
        });
        window.addEventListener('pointerdown', retryAudioPlayback, {capture: true, passive: true});
        window.addEventListener('keydown', retryAudioPlayback, {capture: true});
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) retryAudioPlayback();
        });
        document.addEventListener('wk:citizens-list-refreshed', updatePresence);
        document.addEventListener('wk:page-content-loaded', () => {
            setMicrophoneState(muted);
            setControlsDisabled(room?.state !== 'connected');
            updatePresence();
        });
        window.setInterval(retryAudioPlayback, 5000);
        setMicrophoneState(true);
        connect();
    };

    let listView;
    let gridView;
    let countEl;
    let searchInput;
    let refreshTimer;
    let refreshDebounce;
    let refreshInFlight = false;
    let refreshQueued = false;

    const updateReferences = () => {
        listView = document.getElementById('citizens-list-view');
        gridView = document.getElementById('citizens-grid-view');
        countEl = document.getElementById('citizens-count');
        searchInput = document.getElementById('citizens-search');
    };

    const getActivityFilter = () => new URL(window.location.href).searchParams.get('aktywnosc') || '';
    const hasDynamicFilter = () => ['online', '7d', 'nieaktywni'].includes(getActivityFilter());

    const applySearch = () => {
        const q = searchInput ? searchInput.value.trim().toLowerCase() : '';
        const rows = listView ? listView.querySelectorAll('.tw-user-row') : [];
        const cards = gridView ? gridView.querySelectorAll('.tw-citizen-card') : [];
        let visible = 0;

        rows.forEach(row => {
            const match = !q || row.dataset.search.toLowerCase().includes(q);
            row.classList.toggle('tw-d-none', !match);
            if (match) visible++;
        });
        cards.forEach(card => {
            const match = !q || card.dataset.search.toLowerCase().includes(q);
            card.classList.toggle('tw-d-none', !match);
        });

        if (countEl) countEl.textContent = q ? visible : rows.length;
    };

    const refreshList = async () => {
        if (!hasDynamicFilter()) return;
        if (refreshInFlight) {
            refreshQueued = true;
            return;
        }

        const currentContainer = document.querySelector('[data-view-container]');
        if (!currentContainer) return;
        const viewMode = currentContainer.classList.contains('tw-view-grid') ? 'grid' : 'list';
        const url = new URL(window.location.href);
        url.searchParams.set('partial', '1');
        refreshInFlight = true;

        try {
            const response = await fetch(url, {
                headers: {'X-Requested-With': 'XMLHttpRequest', Accept: 'text/html'},
                credentials: 'same-origin',
            });
            if (!response.ok) return;
            const html = await response.text();
            const documentFragment = new DOMParser().parseFromString(html, 'text/html');
            const nextContainer = documentFragment.querySelector('[data-view-container]');
            const container = document.querySelector('[data-view-container]');
            if (!nextContainer || !container) return;

            container.replaceWith(nextContainer);
            updateReferences();
            applySearch();
            if (window.PagePrefs?.applyView) window.PagePrefs.applyView(viewMode);
            document.dispatchEvent(new CustomEvent('wk:citizens-list-refreshed'));
        } catch (_) {
        } finally {
            refreshInFlight = false;
            if (refreshQueued) {
                refreshQueued = false;
                window.setTimeout(refreshList, 0);
            }
        }
    };

    const scheduleRefresh = () => {
        if (!hasDynamicFilter()) return;
        window.clearTimeout(refreshDebounce);
        refreshDebounce = window.setTimeout(refreshList, 250);
    };
    document.addEventListener('wk:presence-update', scheduleRefresh);

    const scheduleExpiryRefresh = () => {
        window.clearTimeout(refreshTimer);
        if (!hasDynamicFilter()) return;
        refreshTimer = window.setTimeout(() => {
            refreshList();
            scheduleExpiryRefresh();
        }, 60 * 1000);
    };

    updateReferences();
    initializeAudioRoom();
    const initializeCitizensPage = () => {
        updateReferences();
        if (!searchInput) {
            window.clearTimeout(refreshTimer);
            return;
        }

        if (searchInput.dataset.citizensSearchInitialized !== 'true') {
            searchInput.dataset.citizensSearchInitialized = 'true';
            searchInput.addEventListener('input', window.debounce(applySearch, 150));
        }

        scheduleExpiryRefresh();
    };

    document.addEventListener('wk:page-content-loaded', initializeCitizensPage);
    initializeCitizensPage();
});
