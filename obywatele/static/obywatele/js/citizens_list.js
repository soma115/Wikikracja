window.wkOnReady(function () {
    if (window.wkCitizensListControllerInitialized) {
        document.dispatchEvent(new CustomEvent('wk:page-content-loaded'));
        return;
    }
    window.wkCitizensListControllerInitialized = true;

    const initializeAudioRoom = () => {
        const audioInactivityTimeoutMs = 30 * 60 * 1000;
        const audioStatsIntervalMs = 1000;
        const audioStatsWindowMs = 5000;
        const degradedPacketLossPercent = 1;
        const poorPacketLossPercent = 5;
        const audioRequestTimeoutMs = 30000;
        const voiceActivityPollMs = 100;
        const voiceActivityReleaseMs = 300;
        const voiceActivityLevelThreshold = 0.015;
        const defaultAudioCaptureOptions = {
            echoCancellation: true,
            noiseSuppression: true,
            voiceIsolation: true,
            autoGainControl: true,
            googEchoCancellation: true,
            googNoiseSuppression: true,
            googHighpassFilter: true,
            googNoiseSuppression2: true,
            googDAEchoCancellation: true,
        };
        const resolveCaptureOptions = (serverOptions) => {
            const merged = {...defaultAudioCaptureOptions};
            if (serverOptions && typeof serverOptions === 'object') {
                Object.keys(merged).forEach((key) => {
                    if (typeof serverOptions[key] === 'boolean') merged[key] = serverOptions[key];
                });
            }
            return merged;
        };
        const withTimeout = (promise, message) => new Promise((resolve, reject) => {
            const timer = window.setTimeout(() => reject(new Error(message)), audioRequestTimeoutMs);
            promise.then(
                (value) => {
                    window.clearTimeout(timer);
                    resolve(value);
                },
                (error) => {
                    window.clearTimeout(timer);
                    reject(error);
                },
            );
        });
        const configButton = document.getElementById('global-citizens-audio-mute');
        const joinConfigButton = document.getElementById('global-citizens-audio-join');
        const tracksContainer = document.getElementById('citizens-audio-tracks');
        if (!configButton || !joinConfigButton || !tracksContainer || window.wkCitizensAudioRoomInitialized) return;
        window.wkCitizensAudioRoomInitialized = true;

        const getMuteButtons = () => Array.from(document.querySelectorAll('[data-citizens-audio-mute]'));
        const getJoinButtons = () => Array.from(document.querySelectorAll('[data-citizens-audio-join]'));
        const currentUserId = document.documentElement.dataset.userId || '';
        const isCurrentUserVoiceMarker = (marker) =>
            currentUserId !== '' && marker.closest('[data-user-id]')?.dataset.userId === currentUserId;
        const getParticipantPresenceKey = (participant) =>
            /^citizens-audio-([a-f0-9]{32})-/.exec(participant?.identity || '')?.[1] || '';

        const preferenceKey = `wikikracja:citizens-audio:muted:${document.documentElement.dataset.userId || 'anonymous'}`;
        const sessionKey = `wikikracja:citizens-audio:session:${document.documentElement.dataset.userId || 'anonymous'}`;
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
        let joining = false;
        let joined = false;
        let restorePending = joinConfigButton.dataset.initialJoined === 'true';
        let restoreRetryTimer;
        let restoreRetryDelayMs = 1000;
        let roomActive = false;
        let audioSessionId = '';
        let roomActivationGeneration = 0;
        let joinedGeneration = null;
        let latestDisconnectGeneration = 0;
        let currentPresenceKey = '';
        let externalPresenceKeys = new Set(window.wkCitizensAudioPresenceKeys || []);
        let externalMicrophoneStates = new Map(
            Object.entries(window.wkCitizensAudioMicrophoneStates || {}).filter(([key, enabled]) => /^[a-f0-9]{32}$/.test(key) && typeof enabled === 'boolean'),
        );
        const reportedQualityValues = ['excellent', 'good', 'poor', 'lost'];
        let externalQualities = new Map(
            Object.entries(window.wkCitizensAudioQualities || {}).filter(([key, quality]) => /^[a-f0-9]{32}$/.test(key) && reportedQualityValues.includes(quality)),
        );
        let lastReportedQuality;
        let liveKitSdkPromise;
        let retryTimer;
        let retryDelayMs = 1000;
        let leavingPage = false;
        let idleDisconnectTimer;
        let lastActivityAt = Date.now();
        let voiceActivity = false;
        const activeSpeakerPresenceKeys = new Set();
        const liveKitSpeakerPresenceKeys = new Set();
        let liveKitHasSpeakers = false;
        const vadSpeakerPresenceKeys = new Set();
        const voiceActivityAnalysers = new Map();
        let voiceActivityContext = null;
        let voiceActivityTimer = null;
        const pendingAudio = new WeakSet();
        const participantQualities = new Map();
        const remoteAudioTracks = new Map();
        const previousAudioStats = new Map();
        const packetLossSamples = [];
        let audioStatsTimer;
        let samplingAudioStats = false;
        const getPacketLossPercentByPresenceKey = () => {
            const now = Date.now();
            while (packetLossSamples.length && now - packetLossSamples[0].at > audioStatsWindowMs) packetLossSamples.shift();
            const totals = new Map();
            packetLossSamples.forEach(({presenceKey, lost, received}) => {
                const total = totals.get(presenceKey) || {lost: 0, received: 0};
                total.lost += lost;
                total.received += received;
                totals.set(presenceKey, total);
            });
            return new Map(Array.from(totals, ([presenceKey, total]) => [
                presenceKey,
                total.lost + total.received ? (total.lost / (total.lost + total.received)) * 100 : null,
            ]));
        };

        const getWorstConnectionQuality = (presenceKey) => {
            const qualities = participantQualities.get(presenceKey);
            if (!qualities?.size) return null;
            const severity = {unknown: 0, excellent: 1, good: 2, poor: 3, lost: 4};
            return Array.from(qualities.values()).reduce((worst, quality) =>
                (severity[quality] ?? 0) > (severity[worst] ?? 0) ? quality : worst, 'unknown');
        };

        const getDownlinkAudioQuality = () => {
            const now = Date.now();
            let lost = 0;
            let received = 0;
            packetLossSamples.forEach((sample) => {
                if (now - sample.at <= audioStatsWindowMs) {
                    lost += sample.lost;
                    received += sample.received;
                }
            });
            const total = lost + received;
            if (!total) return null;
            const percent = (lost / total) * 100;
            return percent >= poorPacketLossPercent ? 'poor' : percent >= degradedPacketLossPercent ? 'good' : 'excellent';
        };

        const getActiveVoicePresenceKeys = () => {
            if (!joined) return new Set();
            const presenceKeys = new Set(externalPresenceKeys);
            if (currentPresenceKey) presenceKeys.add(currentPresenceKey);
            room?.remoteParticipants.forEach((participant) => {
                const presenceKey = getParticipantPresenceKey(participant);
                if (presenceKey) presenceKeys.add(presenceKey);
            });
            return presenceKeys;
        };

        const updateVoiceQualityMarkers = () => {
            const packetLossByPresenceKey = getPacketLossPercentByPresenceKey();
            const activePresenceKeys = getActiveVoicePresenceKeys();
            document.querySelectorAll('[data-voice-quality-key]').forEach((marker) => {
                const presenceKey = marker.dataset.voiceQualityKey;
                const isOwnMarker = isCurrentUserVoiceMarker(marker);
                const measuredQuality = getWorstConnectionQuality(presenceKey);
                const reportedQuality = presenceKey === currentPresenceKey ? ownReportedQuality() : externalQualities.get(presenceKey);
                const ownQuality = isOwnMarker && joined ? ownReportedQuality() : null;
                const quality = (measuredQuality && measuredQuality !== 'unknown' ? measuredQuality : null)
                    ?? ownQuality
                    ?? reportedQuality
                    ?? (activePresenceKeys.has(presenceKey) || (isOwnMarker && joined) ? 'unknown' : null);
                const packetLossPercent = packetLossByPresenceKey.get(presenceKey);
                if (quality === null && packetLossPercent === undefined) {
                    marker.classList.add('tw-d-none');
                    return;
                }

                const isPoor = quality === 'lost' || quality === 'poor' || packetLossPercent >= poorPacketLossPercent;
                const isDegraded = !isPoor && packetLossPercent >= degradedPacketLossPercent;
                const labelKey = quality === 'lost'
                    ? 'qualityLabelLost'
                    : isPoor
                        ? 'qualityLabelPoor'
                        : isDegraded
                            ? 'qualityLabelDegraded'
                            : quality === 'excellent'
                                ? 'qualityLabelExcellent'
                                : quality === 'good' || packetLossPercent !== undefined
                                    ? 'qualityLabelGood'
                                    : 'qualityLabelUnknown';
                const label = joinConfigButton.dataset[labelKey];
                const colorClass = isPoor || quality === 'lost'
                    ? 'tw-text-danger'
                    : isDegraded
                        ? 'tw-text-warning'
                        : quality === 'excellent' || quality === 'good' || packetLossPercent !== undefined
                            ? 'tw-text-success'
                            : 'tw-text-muted';
                const barsFilled = quality === 'lost'
                    ? 0
                    : isPoor
                        ? 1
                        : isDegraded
                            ? 2
                            : quality === 'excellent'
                                ? 4
                                : quality === 'good' || packetLossPercent !== undefined
                                    ? 3
                                    : 0;
                const lossLabel = packetLossPercent === undefined
                    ? ''
                    : `${packetLossPercent.toLocaleString(document.documentElement.lang || undefined, {minimumFractionDigits: 1, maximumFractionDigits: 1})}%`;
                const accessibleLabel = packetLossPercent === undefined
                    ? label
                    : `${label}. ${joinConfigButton.dataset.qualityLossLabel}: ${lossLabel}`;

                marker.classList.remove('tw-text-danger', 'tw-text-warning', 'tw-text-success', 'tw-text-muted');
                marker.classList.add(colorClass);
                marker.classList.remove('tw-d-none');
                marker.setAttribute('aria-label', accessibleLabel);
                marker.setAttribute('title', accessibleLabel);
                const lossText = marker.querySelector('[data-voice-quality-loss]');
                if (lossText) lossText.textContent = lossLabel;
                marker.querySelectorAll('.tw-voice-bar').forEach((bar, index) => {
                    bar.classList.toggle('tw-voice-bar-on', index < barsFilled);
                });
            });
        };

        const setParticipantConnectionQuality = (participant, quality) => {
            const presenceKey = getParticipantPresenceKey(participant);
            if (!presenceKey) return;
            const participantKey = participant.identity || presenceKey;
            const qualities = participantQualities.get(presenceKey) || new Map();
            qualities.set(participantKey, ['excellent', 'good', 'poor', 'lost'].includes(quality) ? quality : 'unknown');
            participantQualities.set(presenceKey, qualities);
            updateVoiceQualityMarkers();
        };

        const removeParticipantConnectionQuality = (participant) => {
            const presenceKey = getParticipantPresenceKey(participant);
            const qualities = participantQualities.get(presenceKey);
            if (!qualities) return;
            qualities.delete(participant.identity);
            if (!qualities.size) participantQualities.delete(presenceKey);
            updateVoiceQualityMarkers();
        };

        const resetAudioQuality = () => {
            window.clearInterval(audioStatsTimer);
            audioStatsTimer = null;
            remoteAudioTracks.clear();
            previousAudioStats.clear();
            packetLossSamples.length = 0;
            participantQualities.clear();
            lastReportedQuality = undefined;
            updateVoiceQualityMarkers();
        };

        const sampleAudioPacketLoss = async () => {
            if (samplingAudioStats || !remoteAudioTracks.size) return;
            samplingAudioStats = true;
            const deltasByPresenceKey = new Map();

            try {
                await Promise.all(Array.from(remoteAudioTracks, async ([track, presenceKey]) => {
                    let report;
                    try {
                        report = await track.getRTCStatsReport();
                    } catch (_) {
                        return;
                    }
                    if (!report || !remoteAudioTracks.has(track)) return;

                    const previous = previousAudioStats.get(track) || new Map();
                    const current = new Map();
                    let lostDelta = 0;
                    let receivedDelta = 0;
                    for (const stat of report.values()) {
                        if (stat.type !== 'inbound-rtp' || (stat.kind || stat.mediaType) !== 'audio') continue;
                        if (!Number.isFinite(stat.packetsLost) || !Number.isFinite(stat.packetsReceived)) continue;

                        const id = stat.id || String(stat.ssrc || 'audio');
                        const lost = Math.max(0, stat.packetsLost);
                        const received = Math.max(0, stat.packetsReceived);
                        const previousStat = previous.get(id);
                        if (previousStat && lost >= previousStat.lost && received >= previousStat.received) {
                            lostDelta += lost - previousStat.lost;
                            receivedDelta += received - previousStat.received;
                        }
                        current.set(id, {lost, received});
                    }
                    previousAudioStats.set(track, current);
                    if (lostDelta + receivedDelta > 0) {
                        const total = deltasByPresenceKey.get(presenceKey) || {lost: 0, received: 0};
                        total.lost += lostDelta;
                        total.received += receivedDelta;
                        deltasByPresenceKey.set(presenceKey, total);
                    }
                }));
            } finally {
                samplingAudioStats = false;
            }
            if (!joined || !room || room.state !== 'connected') return;

            const now = Date.now();
            deltasByPresenceKey.forEach(({lost, received}, presenceKey) => {
                packetLossSamples.push({presenceKey, lost, received, at: now});
            });
            updateVoiceQualityMarkers();
        };

        const startAudioStatsSampling = (track, presenceKey) => {
            if (!presenceKey || typeof track.getRTCStatsReport !== 'function') return;
            remoteAudioTracks.set(track, presenceKey);
            if (!audioStatsTimer) {
                audioStatsTimer = window.setInterval(sampleAudioPacketLoss, audioStatsIntervalMs);
            }
        };

        const clearSavedSession = () => {
            try {
                window.sessionStorage.removeItem(sessionKey);
            } catch (_) {
            }
        };

        const readSavedSession = () => {
            try {
                const saved = JSON.parse(window.sessionStorage.getItem(sessionKey) || 'null');
                if (!Number.isInteger(saved?.generation) || !Number.isFinite(saved?.lastActivityAt) || !/^[a-f0-9]{32}$/.test(saved?.sessionId || '')) {
                    clearSavedSession();
                    return null;
                }
                if (Date.now() - saved.lastActivityAt >= audioInactivityTimeoutMs || saved.lastActivityAt > Date.now()) {
                    clearSavedSession();
                    return null;
                }
                return saved;
            } catch (_) {
                clearSavedSession();
                return null;
            }
        };

        const saveJoinedSession = () => {
            if (!joined || !Number.isInteger(joinedGeneration) || !audioSessionId) {
                clearSavedSession();
                return;
            }
            try {
                window.sessionStorage.setItem(sessionKey, JSON.stringify({generation: joinedGeneration, lastActivityAt, sessionId: audioSessionId}));
            } catch (_) {
            }
        };

        const createAudioSessionId = () => {
            const bytes = new Uint8Array(16);
            window.crypto.getRandomValues(bytes);
            return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
        };

        const ownReportedQuality = () => {
            if (room?.state !== 'connected') return null;
            const quality = room.localParticipant?.connectionQuality;
            // Prefer LiveKit's local score; use inbound audio stats only when it is unavailable.
            return reportedQualityValues.includes(quality) ? quality : getDownlinkAudioQuality();
        };

        const publishReadyState = async (isReady, handoff = false, generation = joinedGeneration) => {
            if (!audioSessionId) return null;
            lastReportedQuality = ownReportedQuality();
            const response = await window.apiFetch(joinConfigButton.dataset.sessionUrl, {
                method: 'POST',
                body: {
                    session_id: audioSessionId,
                    ready: isReady,
                    microphone_enabled: !requestedMuted,
                    disconnect_generation: Number.isInteger(generation) ? generation : latestDisconnectGeneration,
                    handoff,
                    connection_quality: lastReportedQuality,
                },
                fetchOptions: handoff ? {keepalive: true} : undefined,
            });
            if (!response.ok) throw new Error('Audio readiness could not be updated.');
            return response.json();
        };

        const setMicrophoneState = (isMuted) => {
            muted = isMuted;
            const label = muted ? configButton.dataset.labelOff : configButton.dataset.labelOn;
            getMuteButtons().forEach((button) => {
                const labelElement = button.querySelector('[data-microphone-label]');
                if (labelElement) labelElement.textContent = label;
                button.setAttribute('aria-label', label);
                button.setAttribute('title', label);
                button.setAttribute('aria-pressed', String(!muted));
                button.classList.toggle('tw-btn-primary', muted);
                button.classList.toggle('tw-btn-success', !muted);
                button.querySelector('[data-microphone-on]')?.classList.toggle('tw-d-none', muted);
                button.querySelector('[data-microphone-off]')?.classList.toggle('tw-d-none', !muted);
            });
            updatePresence();
        };

        const setControlsDisabled = (disabled) => {
            getMuteButtons().forEach((button) => {
                button.disabled = disabled;
            });
        };

        const setJoinState = (isJoined) => {
            joined = isJoined;
            if (!joined) resetAudioQuality();
            const label = joined ? joinConfigButton.dataset.leaveLabel : joinConfigButton.dataset.joinLabel;
            getJoinButtons().forEach((button) => {
                button.setAttribute('aria-label', label);
                button.setAttribute('title', label);
                button.setAttribute('aria-pressed', String(joined));
                button.classList.toggle('tw-btn-success', joined);
                button.classList.toggle('tw-btn-primary', !joined);
                button.querySelector('[data-audio-join-label]')?.replaceChildren(document.createTextNode(label));
                button.querySelector('[data-audio-room-on]')?.classList.toggle('tw-d-none', !joined);
                button.querySelector('[data-audio-room-off]')?.classList.toggle('tw-d-none', joined);
            });
            updatePresence();
        };

        const saveMutedPreference = (isMuted) => {
            try {
                window.localStorage.setItem(preferenceKey, String(isMuted));
            } catch (_) {
            }
        };

        const fetchAudioPreferenceState = async () => {
            const response = await fetch(configButton.dataset.preferenceUrl, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: {Accept: 'application/json'},
            });
            if (!response.ok) throw new Error('Audio preferences are unavailable.');
            return response.json();
        };

        const postAudioPreference = async (body) => {
            const response = await window.apiFetch(configButton.dataset.preferenceUrl, {
                method: 'POST',
                body,
            });
            if (!response.ok) throw new Error('Audio preference could not be saved.');
            return response.json();
        };

        const postMutedPreference = async (isMuted, initialize = false) => {
            const result = await postAudioPreference({muted: isMuted, initialize});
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
                setMicrophoneState(joined ? isMuted : true);
                if (joined) {
                    try {
                        applyRoomState(await withTimeout(publishReadyState(true), 'Audio readiness update timed out.'));
                    } catch (_) {
                    }
                }
                return;
            }
            try {
                if (muted !== isMuted) {
                    const update = room.localParticipant.setMicrophoneEnabled(!isMuted);
                    update.then(() => {
                        if (requestedMuted === isMuted || room?.state !== 'connected') return;
                        setMicrophoneState(requestedMuted);
                        void room.localParticipant.setMicrophoneEnabled(!requestedMuted).then(() => setMicrophoneState(requestedMuted)).catch(() => {});
                    }, () => {});
                    await withTimeout(update, 'Timed out while updating the microphone.');
                }
                setMicrophoneState(isMuted);
                if (joined) applyRoomState(await withTimeout(publishReadyState(true), 'Audio readiness update timed out.'));
            } catch (error) {
                console.warn('Could not update the microphone.', error);
                requestedMuted = muted;
                setMicrophoneState(muted);
            }
        };

        const syncMutedPreference = async () => {
            try {
                const state = await fetchAudioPreferenceState();
                applyDisconnectGeneration(Number(state.disconnect_generation));
                await applyMutedPreference(await resolveMutedPreference(state));
            } catch (_) {
            }
        };

        const setJoinControlsDisabled = (disabled) => {
            getJoinButtons().forEach((button) => {
                button.disabled = disabled;
            });
        };

        const scheduleIdleDisconnect = () => {
            window.clearTimeout(idleDisconnectTimer);
            idleDisconnectTimer = null;
            if (!joined) return;
            const remaining = Math.max(0, lastActivityAt + audioInactivityTimeoutMs - Date.now());
            idleDisconnectTimer = window.setTimeout(() => {
                idleDisconnectTimer = null;
                if (!joined) return;
                if (voiceActivity && room?.state === 'connected') {
                    lastActivityAt = Date.now();
                    scheduleIdleDisconnect();
                    return;
                }
                leaveLocalSession();
            }, remaining);
        };

        const markAudioActivity = () => {
            lastActivityAt = Date.now();
            scheduleIdleDisconnect();
        };

        const syncActiveSpeakers = () => {
            activeSpeakerPresenceKeys.clear();
            liveKitSpeakerPresenceKeys.forEach((key) => activeSpeakerPresenceKeys.add(key));
            vadSpeakerPresenceKeys.forEach((key) => activeSpeakerPresenceKeys.add(key));
            document.querySelectorAll('[data-voice-microphone-key]').forEach((marker) => {
                marker.classList.toggle('tw-voice-speaking', activeSpeakerPresenceKeys.has(marker.dataset.voiceMicrophoneKey));
            });
            const hasActiveSpeakers = liveKitHasSpeakers || activeSpeakerPresenceKeys.size > 0;
            if (hasActiveSpeakers === voiceActivity) return;
            voiceActivity = hasActiveSpeakers;
            markAudioActivity();
        };

        const updateVoiceActivity = (speakers) => {
            const speakerList = Array.isArray(speakers) ? speakers : [];
            liveKitHasSpeakers = speakerList.length > 0;
            liveKitSpeakerPresenceKeys.clear();
            speakerList.forEach((speaker) => {
                const presenceKey = getParticipantPresenceKey(speaker);
                if (presenceKey) liveKitSpeakerPresenceKeys.add(presenceKey);
            });
            syncActiveSpeakers();
        };

        const getTrackMediaStream = (track) => {
            if (track?.mediaStream) return track.mediaStream;
            const mediaTrack = track?.mediaStreamTrack;
            return mediaTrack && typeof MediaStream === 'function' ? new MediaStream([mediaTrack]) : null;
        };

        const getVoiceActivityContext = () => {
            const AudioContextCtor = window.AudioContext || window.webkitAudioContext;
            if (!AudioContextCtor) return null;
            if (!voiceActivityContext) {
                try {
                    voiceActivityContext = new AudioContextCtor();
                } catch (_) {
                    return null;
                }
            }
            if (voiceActivityContext.state === 'suspended') {
                voiceActivityContext.resume().catch(() => {});
            }
            return voiceActivityContext;
        };

        const ensureVoiceActivityPolling = () => {
            if (voiceActivityTimer || !voiceActivityAnalysers.size) return;
            voiceActivityTimer = window.setInterval(pollVoiceActivityLevels, voiceActivityPollMs);
        };

        const pollVoiceActivityLevels = () => {
            const now = Date.now();
            voiceActivityAnalysers.forEach((entry) => {
                let speaking = false;
                try {
                    entry.analyser.getByteTimeDomainData(entry.buffer);
                    let sum = 0;
                    for (let index = 0; index < entry.buffer.length; index += 1) {
                        const deviation = (entry.buffer[index] - 128) / 128;
                        sum += deviation * deviation;
                    }
                    const level = Math.sqrt(sum / entry.buffer.length);
                    if (level >= voiceActivityLevelThreshold) {
                        entry.lastLoudAt = now;
                    }
                    speaking = entry.lastLoudAt !== 0 && now - entry.lastLoudAt <= voiceActivityReleaseMs;
                } catch (_) {
                }
                const wasSpeaking = vadSpeakerPresenceKeys.has(entry.presenceKey);
                if (speaking === wasSpeaking) return;
                if (speaking) vadSpeakerPresenceKeys.add(entry.presenceKey);
                else vadSpeakerPresenceKeys.delete(entry.presenceKey);
                syncActiveSpeakers();
            });
        };

        const startVoiceActivityTracking = (track, presenceKey) => {
            if (!presenceKey || voiceActivityAnalysers.has(track)) return;
            const mediaStream = getTrackMediaStream(track);
            if (!mediaStream || !mediaStream.getAudioTracks().length) return;
            const context = getVoiceActivityContext();
            if (!context) return;
            try {
                const source = context.createMediaStreamSource(mediaStream);
                const analyser = context.createAnalyser();
                analyser.fftSize = 512;
                source.connect(analyser);
                voiceActivityAnalysers.set(track, {
                    presenceKey,
                    source,
                    analyser,
                    buffer: new Uint8Array(analyser.fftSize),
                    lastLoudAt: 0,
                });
                ensureVoiceActivityPolling();
            } catch (_) {
            }
        };

        const stopVoiceActivityTracking = (track) => {
            const entry = voiceActivityAnalysers.get(track);
            if (!entry) return;
            voiceActivityAnalysers.delete(track);
            try {
                entry.source.disconnect();
                entry.analyser.disconnect();
            } catch (_) {
            }
            if (vadSpeakerPresenceKeys.delete(entry.presenceKey)) syncActiveSpeakers();
            if (!voiceActivityAnalysers.size) {
                window.clearInterval(voiceActivityTimer);
                voiceActivityTimer = null;
            }
        };

        const stopAllVoiceActivityTracking = () => {
            Array.from(voiceActivityAnalysers.keys()).forEach(stopVoiceActivityTracking);
            if (voiceActivityContext) {
                voiceActivityContext.close().catch(() => {});
                voiceActivityContext = null;
            }
        };

        const resetVoiceActivity = () => {
            voiceActivity = false;
            liveKitHasSpeakers = false;
            liveKitSpeakerPresenceKeys.clear();
            stopAllVoiceActivityTracking();
            syncActiveSpeakers();
        };

        const leaveLocalSession = () => {
            const generation = joinedGeneration;
            if (joined) void publishReadyState(false, false, generation).catch(() => {});
            joinedGeneration = null;
            setJoinState(false);
            setControlsDisabled(false);
            clearSavedSession();
            window.clearTimeout(retryTimer);
            retryTimer = null;
            window.clearTimeout(idleDisconnectTimer);
            idleDisconnectTimer = null;
            resetVoiceActivity();
            const activeRoom = room;
            room = null;
            activeRoom?.disconnect?.();
            setMicrophoneState(true);
            updatePresence();
        };

        const applyDisconnectGeneration = (generation) => {
            if (!Number.isInteger(generation)) return;
            latestDisconnectGeneration = Math.max(latestDisconnectGeneration, generation);
            if (joined && joinedGeneration !== null && generation > joinedGeneration) leaveLocalSession();
        };

        const scheduleSavedJoinRestore = () => {
            if (!restorePending || joined || joining || leavingPage || restoreRetryTimer) return;
            restoreRetryTimer = window.setTimeout(() => {
                restoreRetryTimer = null;
                void joinLocalSession({restoreOnly: true});
            }, restoreRetryDelayMs);
            restoreRetryDelayMs = Math.min(restoreRetryDelayMs * 2, 30000);
        };

        const joinLocalSession = async ({restoreSession = null, restoreOnly = false} = {}) => {
            if (joined || joining || leavingPage) return;
            const restoringExistingSession = Boolean(restoreSession?.sessionId);
            joining = true;
            setJoinControlsDisabled(true);
            setControlsDisabled(true);
            try {
                const state = await withTimeout(fetchAudioPreferenceState(), 'Audio preference request timed out.');
                const generation = Number(state.disconnect_generation);
                const generationMatches = restoringExistingSession ? generation === restoreSession.generation : generation >= latestDisconnectGeneration;
                if (!Number.isInteger(generation) || !generationMatches) {
                    clearSavedSession();
                    return;
                }
                if (restoreOnly) {
                    if (state.joined !== true) {
                        restorePending = false;
                        window.clearTimeout(restoreRetryTimer);
                        restoreRetryTimer = null;
                        clearSavedSession();
                        return;
                    }
                    if (restoringExistingSession) {
                        if (Date.now() - restoreSession.lastActivityAt >= audioInactivityTimeoutMs) {
                            clearSavedSession();
                            return;
                        }
                        lastActivityAt = restoreSession.lastActivityAt;
                    } else {
                        lastActivityAt = Date.now();
                    }
                    requestedMuted = await withTimeout(resolveMutedPreference(state), 'Audio preference request timed out.');
                    saveMutedPreference(requestedMuted);
                } else {
                    const preference = await withTimeout(postAudioPreference({muted: true, initialize: false, joined: true, disconnect_generation: generation}), 'Audio preference request timed out.');
                    if (preference.muted !== true || preference.joined !== true) throw new Error('Voice room preference could not be enabled.');
                    requestedMuted = true;
                    saveMutedPreference(true);
                    lastActivityAt = Date.now();
                }
                latestDisconnectGeneration = generation;
                joinedGeneration = generation;
                audioSessionId = restoringExistingSession ? restoreSession.sessionId : createAudioSessionId();
                setJoinState(true);
                setMicrophoneState(requestedMuted);
                setJoinControlsDisabled(false);
                scheduleIdleDisconnect();
                saveJoinedSession();
                applyRoomState(await withTimeout(publishReadyState(true), 'Audio readiness update timed out.'));
                restorePending = false;
                window.clearTimeout(restoreRetryTimer);
                restoreRetryTimer = null;
                restoreRetryDelayMs = 1000;
            } catch (_) {
                if (joined) {
                    leaveLocalSession();
                } else {
                    setJoinState(false);
                    joinedGeneration = null;
                    clearSavedSession();
                }
                setControlsDisabled(false);
            } finally {
                joining = false;
                setJoinControlsDisabled(false);
                setControlsDisabled(connecting);
                scheduleSavedJoinRestore();
            }
        };

        const leaveAllSessions = async () => {
            if (!joined && !joining) return;
            leaveLocalSession();
            setJoinControlsDisabled(true);
            setControlsDisabled(true);
            try {
                const mutedPreference = await withTimeout(postMutedPreference(true), 'Audio preference request timed out.').catch(() => null);
                await applyMutedPreference(mutedPreference && typeof mutedPreference.muted === 'boolean' ? mutedPreference.muted : true);
                const response = await withTimeout(window.apiFetch(joinConfigButton.dataset.leaveUrl, {
                    method: 'POST',
                    body: {},
                }), 'Voice room leave request timed out.');
                if (!response.ok) throw new Error('Could not leave the voice room on all devices.');
                const state = await response.json();
                applyDisconnectGeneration(Number(state.disconnect_generation));
            } catch (_) {
                console.warn('Could not leave the voice room on all devices.');
            } finally {
                setJoinControlsDisabled(false);
                setControlsDisabled(false);
            }
        };

        const updatePresence = () => {
            const listenerUserIds = new Set(externalPresenceKeys);
            const microphoneStates = new Map(externalMicrophoneStates);
            if (room) {
                room.remoteParticipants.forEach((participant) => {
                    const presenceKey = getParticipantPresenceKey(participant);
                    if (presenceKey && presenceKey !== currentPresenceKey) {
                        listenerUserIds.add(presenceKey);
                        if (typeof participant.isMicrophoneEnabled === 'boolean') {
                            microphoneStates.set(presenceKey, microphoneStates.get(presenceKey) === true || participant.isMicrophoneEnabled);
                        }
                    }
                });
            }
            document.querySelectorAll('[data-voice-listener-key]').forEach((marker) => {
                const isOwnUser = isCurrentUserVoiceMarker(marker);
                marker.classList.toggle('tw-d-none', !listenerUserIds.has(marker.dataset.voiceListenerKey) && !(joined && isOwnUser));
            });
            document.querySelectorAll('[data-voice-microphone-key]').forEach((marker) => {
                const presenceKey = marker.dataset.voiceMicrophoneKey;
                const isOwnUser = isCurrentUserVoiceMarker(marker);
                const ownStateKnown = joined && isOwnUser;
                const present = listenerUserIds.has(presenceKey) || ownStateKnown;
                const stateKnown = ownStateKnown || microphoneStates.has(presenceKey);
                const enabled = ownStateKnown ? !muted : microphoneStates.get(presenceKey) === true;
                marker.classList.toggle('tw-d-none', !present || !stateKnown);
                marker.classList.toggle('tw-text-success', enabled);
                marker.classList.toggle('tw-text-danger', !enabled);
                marker.setAttribute('aria-label', enabled ? marker.dataset.labelOn : marker.dataset.labelOff);
                marker.setAttribute('title', enabled ? marker.dataset.labelOn : marker.dataset.labelOff);
                marker.querySelector('[data-voice-microphone-enabled]')?.classList.toggle('tw-d-none', !enabled);
                marker.querySelector('[data-voice-microphone-muted]')?.classList.toggle('tw-d-none', enabled);
                marker.classList.toggle('tw-voice-speaking', activeSpeakerPresenceKeys.has(presenceKey));
            });
            getMuteButtons().forEach((button) => {
                button.classList.toggle('tw-animate-pulse', listenerUserIds.size > 0);
            });
            updateVoiceQualityMarkers();
        };

        const disconnectLocalRoom = () => {
            roomActivationGeneration += 1;
            window.clearTimeout(retryTimer);
            retryTimer = null;
            resetAudioQuality();
            const activeRoom = room;
            room = null;
            activeRoom?.disconnect?.();
            resetVoiceActivity();
            setControlsDisabled(false);
            setMicrophoneState(joined ? requestedMuted : true);
            updatePresence();
        };

        const applyRoomState = (state) => {
            if (typeof state?.room_active !== 'boolean') return;
            const changed = roomActive !== state.room_active;
            roomActive = state.room_active;
            if (changed && roomActive) roomActivationGeneration += 1;
            if (!roomActive) {
                if (changed || room || retryTimer) disconnectLocalRoom();
            } else if (joined && room?.state !== 'connected') {
                void connect();
            }
        };

        const scheduleReconnect = () => {
            if (!joined || !roomActive || leavingPage || retryTimer) return;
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
            if (!joined || !roomActive || leavingPage || connecting || room?.state === 'connected') return;
            if (!voiceActivity && Date.now() - lastActivityAt >= audioInactivityTimeoutMs) {
                leaveLocalSession();
                return;
            }
            const generationAtStart = joinedGeneration;
            const activationAtStart = roomActivationGeneration;
            connecting = true;
            setControlsDisabled(true);

            try {
                const tokenUrl = new URL(configButton.dataset.tokenUrl, window.location.href);
                tokenUrl.searchParams.set('session_id', audioSessionId);
                const response = await withTimeout(fetch(tokenUrl, {
                    credentials: 'same-origin',
                    cache: 'no-store',
                    headers: {Accept: 'application/json'},
                }), 'Voice token request timed out.');
                if (response.status === 409) {
                    // The room may have stopped being ready while a websocket update was in flight.
                    const state = await withTimeout(publishReadyState(true), 'Audio readiness update timed out.');
                    if (!joined || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                    applyRoomState(state);
                    return;
                }
                if (!response.ok) throw new Error('Voice token is unavailable.');

                const credentials = await response.json();
                const tokenGeneration = Number(credentials.disconnect_generation);
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                if (!Number.isInteger(tokenGeneration) || tokenGeneration !== joinedGeneration) {
                    applyDisconnectGeneration(Number.isInteger(tokenGeneration) ? tokenGeneration : latestDisconnectGeneration + 1);
                    return;
                }
                requestedMuted = await withTimeout(resolveMutedPreference(credentials), 'Audio preference request timed out.');
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                saveMutedPreference(requestedMuted);
                currentPresenceKey = /^[a-f0-9]{32}$/.test(credentials.presence_key || '') ? credentials.presence_key : '';
                const sdk = await withTimeout(loadLiveKitSdk(), 'LiveKit SDK load timed out.');
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                room = new sdk.Room({audioCaptureDefaults: resolveCaptureOptions(credentials.capture_options)});
                room
                    .on(sdk.RoomEvent.TrackSubscribed, (track, _publication, participant) => {
                        const participantPresenceKey = getParticipantPresenceKey(participant);
                        if (track.kind !== 'audio' || (currentPresenceKey && participantPresenceKey === currentPresenceKey)) return;
                        startAudioStatsSampling(track, participantPresenceKey);
                        startVoiceActivityTracking(track, participantPresenceKey);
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
                        stopVoiceActivityTracking(track);
                        const presenceKey = remoteAudioTracks.get(track);
                        remoteAudioTracks.delete(track);
                        previousAudioStats.delete(track);
                        if (presenceKey && !Array.from(remoteAudioTracks.values()).includes(presenceKey)) {
                            for (let index = packetLossSamples.length - 1; index >= 0; index--) {
                                if (packetLossSamples[index].presenceKey === presenceKey) packetLossSamples.splice(index, 1);
                            }
                        }
                        if (!remoteAudioTracks.size) {
                            window.clearInterval(audioStatsTimer);
                            audioStatsTimer = null;
                        }
                        updateVoiceQualityMarkers();
                        track.detach().forEach((audio) => {
                            pendingAudio.delete(audio);
                            audio.remove();
                        });
                    })
                    .on(sdk.RoomEvent.ParticipantConnected, (participant) => {
                        setParticipantConnectionQuality(participant, participant?.connectionQuality);
                        updatePresence();
                    })
                    .on(sdk.RoomEvent.ParticipantDisconnected, (participant) => {
                        removeParticipantConnectionQuality(participant);
                        updatePresence();
                    })
                    .on(sdk.RoomEvent.ActiveSpeakersChanged, updateVoiceActivity)
                    .on(sdk.RoomEvent.Disconnected, () => {
                        resetAudioQuality();
                        setControlsDisabled(false);
                        setJoinState(joined);
                        resetVoiceActivity();
                        setMicrophoneState(joined ? requestedMuted : true);
                        updatePresence();
                        scheduleReconnect();
                    });
                if (sdk.RoomEvent.LocalTrackPublished) {
                    room.on(sdk.RoomEvent.LocalTrackPublished, (publication) => {
                        if (publication?.kind === 'audio' || publication?.source === sdk.Track?.Source?.Microphone) {
                            startVoiceActivityTracking(publication.track, currentPresenceKey);
                        }
                    });
                }
                if (sdk.RoomEvent.LocalTrackUnpublished) {
                    room.on(sdk.RoomEvent.LocalTrackUnpublished, (publication) => {
                        stopVoiceActivityTracking(publication?.track);
                    });
                }
                if (sdk.RoomEvent.ConnectionQualityChanged) {
                    room.on(sdk.RoomEvent.ConnectionQualityChanged, (quality, participant) => {
                        setParticipantConnectionQuality(participant, quality);
                        if (participant === room.localParticipant && joined && ownReportedQuality() !== lastReportedQuality) {
                            void publishReadyState(true).then(applyRoomState).catch(() => {});
                        }
                    });
                }

                await withTimeout(room.connect(credentials.url, credentials.token), 'Voice room connection timed out.');
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) {
                    room.disconnect();
                    room = null;
                    return;
                }
                window.clearTimeout(retryTimer);
                retryTimer = null;
                retryDelayMs = 1000;
                setControlsDisabled(false);
                setJoinState(joined);
                setParticipantConnectionQuality(room.localParticipant, room.localParticipant.connectionQuality);
                room.remoteParticipants.forEach((participant) => {
                    setParticipantConnectionQuality(participant, participant.connectionQuality);
                });
                const microphonePublication = room.localParticipant.getTrackPublication?.(sdk.Track?.Source?.Microphone);
                if (microphonePublication?.track) {
                    startVoiceActivityTracking(microphonePublication.track, currentPresenceKey);
                }
                updatePresence();
                scheduleIdleDisconnect();
                const desiredMuted = requestedMuted;
                try {
                    const update = room.localParticipant.setMicrophoneEnabled(!desiredMuted);
                    update.then(() => {
                        if (room?.state !== 'connected' || requestedMuted === desiredMuted) return;
                        setMicrophoneState(requestedMuted);
                        void room.localParticipant.setMicrophoneEnabled(!requestedMuted).then(() => setMicrophoneState(requestedMuted)).catch(() => {});
                    }, () => {});
                    await withTimeout(update, 'Timed out while setting the initial microphone state.');
                    setMicrophoneState(requestedMuted);
                } catch (error) {
                    console.warn('Could not set the initial microphone state.', error);
                    requestedMuted = true;
                    setMicrophoneState(true);
                }
            } catch (_) {
                resetAudioQuality();
                if (room) {
                    room.disconnect();
                    room = null;
                }
                resetVoiceActivity();
                setJoinState(joined);
                setMicrophoneState(joined ? requestedMuted : true);
                updatePresence();
                scheduleReconnect();
            } finally {
                connecting = false;
                if (joined && roomActive && room?.state !== 'connected') scheduleReconnect();
            }
        };

        document.addEventListener('click', async (event) => {
            const joinButton = event.target.closest('[data-citizens-audio-join]');
            if (joinButton) {
                if (joined) void leaveAllSessions();
                else void joinLocalSession();
                return;
            }

            const muteButton = event.target.closest('[data-citizens-audio-mute]');
            if (!muteButton || muteButton.disabled) return;
            if (!joined) {
                void (async () => {
                    await joinLocalSession();
                    if (!joined) return;
                    try {
                        const state = await withTimeout(postMutedPreference(false), 'Audio preference request timed out.');
                        await applyMutedPreference(state.muted);
                    } catch (error) {
                        console.warn('Could not enable the microphone.', error);
                    }
                })();
                return;
            }
            const nextMuted = !requestedMuted;
            setControlsDisabled(room?.state === 'connected');
            try {
                if (nextMuted) await applyMutedPreference(true);
                const state = await withTimeout(postMutedPreference(nextMuted), 'Audio preference request timed out.');
                await applyMutedPreference(state.muted);
            } catch (error) {
                console.warn('Could not update the microphone preference.', error);
                if (nextMuted) await applyMutedPreference(true);
            } finally {
                setControlsDisabled(connecting);
            }
        });

        document.addEventListener('wk:citizens-audio-mute', (event) => {
            void applyMutedPreference(event.detail);
        });
        document.addEventListener('wk:citizens-audio-disconnect-all', (event) => {
            applyDisconnectGeneration(Number(event.detail));
        });
        document.addEventListener('wk:citizens-audio-presence', (event) => {
            const detail = event.detail || {};
            const presenceKeys = Array.isArray(detail) ? detail : detail.presenceKeys;
            externalPresenceKeys = new Set(
                Array.isArray(presenceKeys)
                    ? presenceKeys.filter((key) => typeof key === 'string' && /^[a-f0-9]{32}$/.test(key))
                    : [],
            );
            const states = !Array.isArray(detail) && detail.microphoneStates && typeof detail.microphoneStates === 'object' ? detail.microphoneStates : {};
            externalMicrophoneStates = new Map(
                Object.entries(states).filter(([key, enabled]) => externalPresenceKeys.has(key) && typeof enabled === 'boolean'),
            );
            const reportedQualities = !Array.isArray(detail) && detail.qualities && typeof detail.qualities === 'object' ? detail.qualities : {};
            externalQualities = new Map(
                Object.entries(reportedQualities).filter(([key, quality]) => externalPresenceKeys.has(key) && reportedQualityValues.includes(quality)),
            );
            applyRoomState(detail);
            updatePresence();
        });
        document.addEventListener('wk:citizens-audio-room-state', (event) => {
            applyRoomState(event.detail);
        });
        document.addEventListener('wk:shared-websocket-open', () => {
            void syncMutedPreference();
        });

        window.addEventListener('pagehide', () => {
            leavingPage = true;
            saveJoinedSession();
            if (joined) void publishReadyState(true, true).catch(() => {});
            window.clearTimeout(restoreRetryTimer);
            restoreRetryTimer = null;
            window.clearTimeout(retryTimer);
            retryTimer = null;
            resetAudioQuality();
            room?.disconnect?.();
        });
        window.addEventListener('pageshow', (event) => {
            if (!event.persisted) return;
            leavingPage = false;
            if (joined) void publishReadyState(true).then(applyRoomState).catch(() => {});
            else if (restorePending) void joinLocalSession({restoreOnly: true});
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
        document.addEventListener('wk:citizens-list-refreshed', () => {
            updatePresence();
            updateVoiceQualityMarkers();
        });
        document.addEventListener('wk:page-content-loaded', () => {
            setJoinState(joined);
            setJoinControlsDisabled(false);
            setMicrophoneState(muted);
            setControlsDisabled(connecting);
            updatePresence();
            updateVoiceQualityMarkers();
        });
        ['click', 'input', 'keydown', 'pointerdown', 'scroll'].forEach((eventName) => {
            window.addEventListener(eventName, markAudioActivity, {capture: true, passive: true});
        });
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) return;
            if (joined && !leavingPage) {
                if (!voiceActivity && Date.now() - lastActivityAt >= audioInactivityTimeoutMs) {
                    leaveLocalSession();
                    return;
                }
                void publishReadyState(true).then(applyRoomState).catch(() => {});
            }
            scheduleIdleDisconnect();
        });
        window.setInterval(retryAudioPlayback, 5000);
        window.setInterval(() => {
            if (joined && !leavingPage) void publishReadyState(true).then(applyRoomState).catch(() => {});
        }, 30000);
        setJoinState(false);
        setJoinControlsDisabled(false);
        setMicrophoneState(true);
        setControlsDisabled(false);
        const navigationType = window.performance?.getEntriesByType?.('navigation')?.[0]?.type;
        const savedSession = navigationType === 'reload' ? readSavedSession() : null;
        if (joinConfigButton.dataset.initialJoined === 'true') {
            if (savedSession) void joinLocalSession({restoreSession: savedSession, restoreOnly: true});
            else {
                clearSavedSession();
                void joinLocalSession({restoreOnly: true});
            }
        } else {
            clearSavedSession();
        }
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

    const namesHiddenStorageKey = 'wikikracja:citizens:hide-names';
    const readNamesHidden = () => {
        try {
            return window.localStorage.getItem(namesHiddenStorageKey) === 'true';
        } catch (_) {
            return false;
        }
    };
    const readNamesHiddenAttribute = () => document.documentElement.getAttribute('data-citizen-names-hidden') === 'true';
    const syncNamesToggleButtons = (hidden) => {
        document.querySelectorAll('[data-citizen-names-toggle]').forEach((button) => {
            button.setAttribute('aria-pressed', String(hidden));
        });
    };
    const applyNamesHidden = (hidden) => {
        document.documentElement.setAttribute('data-citizen-names-hidden', hidden ? 'true' : 'false');
        syncNamesToggleButtons(hidden);
    };
    document.addEventListener('click', (event) => {
        const toggle = event.target.closest('[data-citizen-names-toggle]');
        if (!toggle || event.citizenNamesToggleHandled) return;
        event.citizenNamesToggleHandled = true;
        const hidden = !readNamesHiddenAttribute();
        try {
            window.localStorage.setItem(namesHiddenStorageKey, String(hidden));
        } catch (_) {
        }
        applyNamesHidden(hidden);
    });
    document.addEventListener('wk:page-content-loaded', () => {
        syncNamesToggleButtons(readNamesHiddenAttribute());
    });
    applyNamesHidden(readNamesHidden());
});
