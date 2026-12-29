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
        const roomInactiveGraceMs = 8000;
        const microphoneBackgroundRecoveryDelayMs = 2000;
        const voiceActivityPollMs = 100;
        const voiceActivityReleaseMs = 300;
        const voiceActivityLevelThreshold = 0.02;
        const floorHeartbeatMs = 1000;
        const floorRequestTimeoutMs = 5000;
        const defaultAudioCaptureOptions = {
            echoCancellation: true,
            noiseSuppression: true,
            voiceIsolation: true,
            autoGainControl: true,
            channelCount: 1,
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
                    if (key === 'channelCount') {
                        if (Number.isInteger(serverOptions[key]) && serverOptions[key] > 0) merged[key] = serverOptions[key];
                        return;
                    }
                    if (typeof serverOptions[key] === 'boolean') merged[key] = serverOptions[key];
                });
            }
            return merged;
        };
        const withTimeout = (promise, message, timeoutMs = audioRequestTimeoutMs) => new Promise((resolve, reject) => {
            const timer = window.setTimeout(() => reject(new Error(message)), timeoutMs);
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
        const shareOverlay = document.getElementById('citizens-screen-share-overlay');
        const shareGrid = document.getElementById('citizens-screen-share-grid');
        const shareCloseButton = document.getElementById('citizens-screen-share-close');
        const shareResizeHandle = document.getElementById('citizens-screen-share-resize');
        if (!configButton || !joinConfigButton || window.wkCitizensAudioRoomInitialized) return;
        window.wkCitizensAudioRoomInitialized = true;

        // hx-boost swaps only the contents of <body>, so the audio elements of
        // remote participants live outside it and navigation never detaches them.
        let tracksContainer = document.getElementById('citizens-audio-tracks');
        if (!tracksContainer) {
            tracksContainer = document.createElement('div');
            tracksContainer.id = 'citizens-audio-tracks';
            tracksContainer.className = 'tw-hidden';
            tracksContainer.setAttribute('aria-hidden', 'true');
        }
        if (tracksContainer.parentNode !== document.documentElement) {
            document.documentElement.appendChild(tracksContainer);
        }

        const screenShareViewing = Boolean(shareOverlay && shareGrid && shareCloseButton);
        // The publish/watch controls live on the meetings page, so they mount and
        // unmount with hx-boost swaps — always query the current DOM instead of
        // capturing references. Publishing capability is independent of whether
        // the button is currently mounted.
        const getShareButton = () => document.querySelector('[data-citizens-screen-share]');
        const getShareIndicatorButton = () => document.querySelector('[data-citizens-screen-share-indicator]');
        const meetingsPageActive = () => Boolean(document.querySelector('[data-meetings-page]'));
        const screenSharePublishing = Boolean(
            screenShareViewing &&
            navigator.mediaDevices && typeof navigator.mediaDevices.getDisplayMedia === 'function',
        );
        const TRACK_SOURCE_SCREEN_SHARE = 'screen_share';
        const TRACK_SOURCE_SCREEN_SHARE_AUDIO = 'screen_share_audio';
        const LOCAL_SCREEN_SHARE_TILE_KEY = 'local-screen-share';
        const SCREEN_SHARE_TAKEOVER_GRACE_MS = 1000;
        const SCREEN_SHARE_CAPTURE_RESOLUTION = {
            width: 2560,
            height: 1440,
            frameRate: 5,
        };
        const SCREEN_SHARE_PUBLISH_OPTIONS = {
            screenShareEncoding: {
                maxBitrate: 4000000,
                maxFramerate: 5,
                priority: 'medium',
            },
            degradationPreference: 'maintain-resolution',
        };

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
        const SOLO_MIC_AUTO_MUTE_MS = 5 * 60 * 1000;
        let soloMicAutoMuteTimer = null;
        let requestedMuted = readMutedPreference() ?? true;
        let room;
        let muted = true;
        let connecting = false;
        let connectPromise = null;
        let joining = false;
        let joined = false;
        let restorePending = joinConfigButton.dataset.initialJoined === 'true';
        let restoreRetryTimer;
        let restoreRetryDelayMs = 1000;
        let roomActive = false;
        let readyAccountCount = null;
        let audioSessionId = '';
        let roomActivationGeneration = 0;
        let joinedGeneration = null;
        let latestDisconnectGeneration = 0;
        // True while this browser session owns the server-side media lease.
        let isAudioOwner = false;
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
        let roomTeardownTimer;
        let leavingPage = false;
        let idleDisconnectTimer;
        let screenWakeLockSentinel = null;
        let screenWakeLockRequestPending = false;
        let microphoneRecoveryTimer;
        let lastActivityAt = Date.now();
        let voiceActivity = false;
        const activeSpeakerPresenceKeys = new Set();
        const liveKitSpeakerPresenceKeys = new Set();
        let liveKitHasSpeakers = false;
        const vadSpeakerPresenceKeys = new Set();
        const voiceActivityAnalysers = new Map();
        let voiceActivityContext = null;
        let voiceActivityTimer = null;
        let floorSpeakerKey = '';
        let floorExpiresAtLocal = 0;
        let floorStateUpdatedAt = 0;
        let floorExpiryTimer = null;
        let floorHeartbeatTimer = null;
        let floorClaimChain = Promise.resolve();
        let ownVoiceActivity = false;
        let floorAttemptedWhileBlocked = false;
        let floorBlockedVoiceEpisode = false;
        const floorCuePlayers = new Map();
        let microphonePublishSequence = 0;
        const pendingAudio = new WeakSet();
        const participantQualities = new Map();
        const remoteAudioTracks = new Map();
        const previousAudioStats = new Map();
        const packetLossSamples = [];
        let audioStatsTimer;
        let samplingAudioStats = false;
        let sharingScreen = false;
        let sharingScreenPending = false;
        let screenShareOverlayOpen = false;
        let screenShareSuppressed = false;
        const screenShareTiles = new Map();
        const remoteScreenShareClaims = new Map();
        let screenShareTracks = [];
        let screenShareCaptureEpoch = 0;
        let myScreenShareStartedAt = 0;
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

        const shouldKeepScreenAwake = () => joined && roomActive && !leavingPage;

        const releaseScreenWakeLock = () => {
            const sentinel = screenWakeLockSentinel;
            screenWakeLockSentinel = null;
            if (!sentinel || sentinel.released) return;
            try {
                sentinel.release()?.catch?.(() => {});
            } catch (_) {
            }
        };

        const syncScreenWakeLock = () => {
            if (screenWakeLockSentinel?.released) screenWakeLockSentinel = null;
            if (!shouldKeepScreenAwake() || document.hidden) {
                releaseScreenWakeLock();
                return;
            }
            if (!navigator.wakeLock || typeof navigator.wakeLock.request !== 'function' || screenWakeLockSentinel || screenWakeLockRequestPending) return;
            screenWakeLockRequestPending = true;
            navigator.wakeLock.request('screen').then((sentinel) => {
                screenWakeLockRequestPending = false;
                if (!shouldKeepScreenAwake() || document.hidden) {
                    try {
                        sentinel.release()?.catch?.(() => {});
                    } catch (_) {
                    }
                    return;
                }
                screenWakeLockSentinel = sentinel;
                sentinel.addEventListener?.('release', () => {
                    if (screenWakeLockSentinel === sentinel) screenWakeLockSentinel = null;
                });
            }).catch(() => {
                screenWakeLockRequestPending = false;
            });
        };

        const getLocalMicrophoneCapture = () => {
            const publication = room?.localParticipant?.getTrackPublication?.('microphone');
            const track = publication?.track || null;
            const mediaTrack = track?.mediaStreamTrack || null;
            return {
                track,
                healthy: Boolean(mediaTrack && mediaTrack.readyState === 'live' && mediaTrack.muted !== true),
            };
        };

        const isMicrophoneCaptureExpected = () => joined && isAudioOwner && !requestedMuted && room?.state === 'connected';

        const recoverMicrophoneCaptureAfterBackground = async () => {
            if (document.hidden || !isMicrophoneCaptureExpected()) return;
            const beforeRecovery = getLocalMicrophoneCapture();
            if (beforeRecovery.healthy) return;

            let recoveryError = null;
            try {
                if (beforeRecovery.track && typeof beforeRecovery.track.restartTrack === 'function') {
                    await beforeRecovery.track.restartTrack();
                    stopVoiceActivityTracking(beforeRecovery.track);
                    startVoiceActivityTracking(beforeRecovery.track, currentPresenceKey);
                }
                await syncMicrophonePublication();
            } catch (error) {
                recoveryError = error;
            }
            if (!isMicrophoneCaptureExpected() || getLocalMicrophoneCapture().healthy) return;
            console.warn('[citizens-audio] Microphone capture did not recover after the browser returned to the foreground.', recoveryError || '');
            const label = configButton.dataset.microphoneRecoveryFailedLabel;
            if (label) window.showToast?.(label);
        };

        const scheduleMicrophoneCaptureRecovery = () => {
            if (microphoneRecoveryTimer) return;
            microphoneRecoveryTimer = window.setTimeout(() => {
                microphoneRecoveryTimer = null;
                void recoverMicrophoneCaptureAfterBackground();
            }, microphoneBackgroundRecoveryDelayMs);
        };

        const reconcileAudioOwnership = (state) => {
            if (!state || typeof state.is_owner !== 'boolean' || state.is_owner === isAudioOwner) return;
            isAudioOwner = state.is_owner;
            notifyTranscriptionMic();
            // Reconnect so the microphone and remote audio are renegotiated with
            // the correct role: a fresh token re-establishes ownership server-side
            // and the subscribe handlers apply the new ownership state.
            if (room) {
                console.warn('[citizens-audio] Audio ownership changed; reconnecting room for renegotiation.');
                disconnectRoomPreservingScreenShare(room, 'audio ownership change');
            }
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
            const state = await response.json();
            reconcileAudioOwnership(state);
            return state;
        };

        const floorIsActive = () => Boolean(floorSpeakerKey && floorExpiresAtLocal > Date.now());
        const floorOwnedByMe = () => floorIsActive() && floorSpeakerKey === currentPresenceKey;
        const floorBlockedForMe = () => floorIsActive() && floorSpeakerKey !== currentPresenceKey;
        const canControlFloor = () => Boolean(
            joined && isAudioOwner && !requestedMuted && audioSessionId && currentPresenceKey &&
            room?.state === 'connected' && configButton.dataset.floorUrl,
        );
        const shouldEnableMicrophonePublication = () => !requestedMuted && isAudioOwner && !floorBlockedForMe();

        const syncMicrophonePublication = async () => {
            const sequence = ++microphonePublishSequence;
            if (!joined || room?.state !== 'connected' || typeof room.localParticipant?.setMicrophoneEnabled !== 'function') {
                notifyTranscriptionMic();
                return false;
            }
            const enabled = shouldEnableMicrophonePublication();
            const publication = room.localParticipant.getTrackPublication?.('microphone');
            if (!enabled && !requestedMuted && isAudioOwner && floorBlockedForMe() && !publication?.track) {
                const createLocalAudioTrack = window.LivekitClient?.createLocalAudioTrack;
                if (typeof createLocalAudioTrack === 'function' && typeof room.localParticipant.publishTrack === 'function') {
                    const track = await createLocalAudioTrack({...room.options?.audioCaptureDefaults});
                    try {
                        await track.mute?.();
                        await room.localParticipant.publishTrack(track);
                    } catch (error) {
                        track.stop?.();
                        throw error;
                    }
                    syncOwnVoiceActivityTracking();
                    await room.localParticipant.setMicrophoneEnabled(shouldEnableMicrophonePublication());
                    if (sequence === microphonePublishSequence) notifyTranscriptionMic();
                    return true;
                }
            }
            await room.localParticipant.setMicrophoneEnabled(enabled);
            if (sequence === microphonePublishSequence) notifyTranscriptionMic();
            return true;
        };

        const playFloorCue = (kind) => {
            const cueUrl = kind === 'blocked'
                ? configButton.dataset.floorBlockedCueUrl
                : configButton.dataset.floorAvailableCueUrl;
            if (!cueUrl) return;
            try {
                let audio = floorCuePlayers.get(kind);
                if (!audio) {
                    audio = new Audio(cueUrl);
                    audio.preload = 'auto';
                    audio.volume = kind === 'blocked' ? 0.55 : 0.75;
                    floorCuePlayers.set(kind, audio);
                }
                const playSequentially = (remaining) => {
                    if (audio.currentTime > 0) {
                        try { audio.currentTime = 0; } catch (_) {}
                    }
                    let onEnded = null;
                    if (remaining > 1) {
                        onEnded = () => {
                            audio.removeEventListener('ended', onEnded);
                            playSequentially(remaining - 1);
                        };
                        audio.addEventListener('ended', onEnded, {once: true});
                    }
                    try {
                        void audio.play().catch(() => {
                            if (onEnded) audio.removeEventListener('ended', onEnded);
                        });
                    } catch (_) {
                        if (onEnded) audio.removeEventListener('ended', onEnded);
                    }
                };
                playSequentially(kind === 'blocked' ? 2 : 1);
            } catch (_) {
            }
        };

        const noteBlockedVoiceAttempt = () => {
            floorAttemptedWhileBlocked = true;
            if (floorBlockedVoiceEpisode) return;
            floorBlockedVoiceEpisode = true;
            playFloorCue('blocked');
        };

        const scheduleFloorExpiry = () => {
            window.clearTimeout(floorExpiryTimer);
            floorExpiryTimer = null;
            if (!floorIsActive()) return;
            floorExpiryTimer = window.setTimeout(() => {
                floorExpiryTimer = null;
                floorSpeakerKey = '';
                floorExpiresAtLocal = 0;
                if (floorAttemptedWhileBlocked) {
                    floorAttemptedWhileBlocked = false;
                    playFloorCue('available');
                }
                setMicrophoneState(muted);
                updatePresence();
                void syncMicrophonePublication().catch(() => {});
                if (ownVoiceActivity) void requestFloorClaim();
                syncFloorHeartbeat();
            }, Math.max(0, floorExpiresAtLocal - Date.now()));
        };

        const applyFloorState = (floor) => {
            if (!floor || typeof floor !== 'object') return;
            const updatedAt = Number.isFinite(floor.updated_at) ? floor.updated_at : 0;
            if (updatedAt < floorStateUpdatedAt) return;
            floorStateUpdatedAt = Math.max(floorStateUpdatedAt, updatedAt);
            const wasActive = floorIsActive();
            const speakerKey = typeof floor.speaker_key === 'string' && /^[a-f0-9]{32}$/.test(floor.speaker_key) ? floor.speaker_key : '';
            const expiresInMs = Number.isFinite(floor.expires_in_ms) ? Math.max(0, floor.expires_in_ms) : 0;
            floorSpeakerKey = speakerKey && expiresInMs > 0 ? speakerKey : '';
            floorExpiresAtLocal = floorSpeakerKey ? Date.now() + expiresInMs : 0;
            scheduleFloorExpiry();
            if (wasActive && !floorIsActive() && floorAttemptedWhileBlocked) {
                floorAttemptedWhileBlocked = false;
                playFloorCue('available');
            }
            setMicrophoneState(muted);
            updatePresence();
            void syncMicrophonePublication().catch(() => {});
            syncFloorHeartbeat();
        };

        const postFloorState = async (speaking, fetchOptions = undefined) => {
            const response = await withTimeout(window.apiFetch(configButton.dataset.floorUrl, {
                method: 'POST',
                body: {session_id: audioSessionId, speaking},
                fetchOptions,
            }), 'Voice floor state update timed out.', floorRequestTimeoutMs);
            if (!response.ok) throw new Error('Voice floor state could not be updated.');
            return response.json();
        };

        const requestFloorClaim = ({speaking = true, force = false} = {}) => {
            if (!canControlFloor()) return Promise.resolve(false);
            if (speaking && floorBlockedForMe() && !force) {
                noteBlockedVoiceAttempt();
                return Promise.resolve(false);
            }
            floorClaimChain = floorClaimChain.then(async () => {
                try {
                    const state = await postFloorState(speaking);
                    applyFloorState(state);
                    if (speaking && state?.granted === false && state?.speaker_key !== currentPresenceKey) noteBlockedVoiceAttempt();
                    return state?.granted === true;
                } catch (_) {
                    return false;
                }
            });
            return floorClaimChain;
        };

        const releaseFloor = (fetchOptions = undefined) => {
            if (!floorOwnedByMe() || !audioSessionId || !configButton.dataset.floorUrl) return;
            floorSpeakerKey = '';
            floorExpiresAtLocal = 0;
            scheduleFloorExpiry();
            setMicrophoneState(muted);
            updatePresence();
            floorClaimChain = floorClaimChain.then(async () => {
                try {
                    applyFloorState(await postFloorState(false, fetchOptions));
                } catch (_) {
                }
            });
        };

        const syncFloorHeartbeat = () => {
            const shouldHeartbeat = ownVoiceActivity && canControlFloor() && !floorBlockedForMe();
            if (shouldHeartbeat && !floorHeartbeatTimer) {
                floorHeartbeatTimer = window.setInterval(() => {
                    void requestFloorClaim();
                }, floorHeartbeatMs);
            }
            if (!shouldHeartbeat && floorHeartbeatTimer) {
                window.clearInterval(floorHeartbeatTimer);
                floorHeartbeatTimer = null;
            }
        };

        const stopFloorParticipation = () => {
            ownVoiceActivity = false;
            floorAttemptedWhileBlocked = false;
            floorBlockedVoiceEpisode = false;
            window.clearInterval(floorHeartbeatTimer);
            floorHeartbeatTimer = null;
        };

        const handleOwnVoiceActivity = (speaking) => {
            if (speaking === ownVoiceActivity) return;
            ownVoiceActivity = speaking;
            if (!speaking) floorBlockedVoiceEpisode = false;
            if (!canControlFloor()) {
                syncFloorHeartbeat();
                return;
            }
            if (speaking) {
                if (floorBlockedForMe()) noteBlockedVoiceAttempt();
                else void requestFloorClaim();
            } else if (floorOwnedByMe()) {
                // This final heartbeat anchors the one-second grace period at
                // the start of silence rather than at the last periodic tick.
                void requestFloorClaim({speaking: true, force: true});
            }
            syncFloorHeartbeat();
        };

        const setMicrophoneState = (isMuted) => {
            muted = isMuted;
            const floorOwned = floorOwnedByMe();
            const floorBlocked = !muted && floorBlockedForMe();
            const label = muted
                ? configButton.dataset.labelOff
                : floorOwned
                    ? configButton.dataset.microphoneFloorLabel || configButton.dataset.labelOn
                    : floorBlocked
                        ? configButton.dataset.microphoneBlockedLabel || configButton.dataset.labelOn
                        : configButton.dataset.labelOn;
            getMuteButtons().forEach((button) => {
                const labelElement = button.querySelector('[data-microphone-label]');
                if (labelElement) labelElement.textContent = label;
                button.setAttribute('aria-label', label);
                button.setAttribute('title', label);
                button.setAttribute('aria-pressed', String(!muted));
                button.classList.toggle('tw-btn-primary', muted);
                button.classList.toggle('tw-btn-success', !muted && !floorBlocked);
                button.classList.toggle('tw-btn-warning', floorBlocked);
                const visual = muted ? 'off' : floorOwned ? 'floor' : floorBlocked ? 'blocked' : 'on';
                button.querySelector('[data-microphone-on]')?.classList.toggle('tw-d-none', visual !== 'on');
                button.querySelector('[data-microphone-off]')?.classList.toggle('tw-d-none', visual !== 'off');
                button.querySelector('[data-microphone-floor]')?.classList.toggle('tw-d-none', visual !== 'floor');
                button.querySelector('[data-microphone-blocked]')?.classList.toggle('tw-d-none', visual !== 'blocked');
            });
            updatePresence();
            notifyTranscriptionMic();
        };

        const notifyTranscriptionMic = () => {
            let track = null;
            let available = false;
            if (isAudioOwner && joined && room && room.state === 'connected' && !muted && floorOwnedByMe()) {
                const publication = room.localParticipant?.getTrackPublication?.('microphone');
                track = publication?.track?.mediaStreamTrack || null;
                available = Boolean(track);
            }
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic', {detail: {track, active: available}}));
        };

        const setControlsDisabled = (disabled) => {
            getMuteButtons().forEach((button) => {
                button.disabled = disabled;
            });
            syncScreenShareButton();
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
            syncScreenWakeLock();
            // Meetings and other modules react to the local participation state
            // (e.g. topic controls are limited to voice participants).
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-join-state', {detail: {joined}}));
        };

        const saveMutedPreference = (isMuted) => {
            try {
                window.localStorage.setItem(preferenceKey, String(isMuted));
            } catch (_) {
            }
        };

        const deviceButton = document.getElementById('global-citizens-audio-device');
        const deviceMenu = document.querySelector('[data-citizens-audio-device-menu]');
        const devicePreferenceKey = `wikikracja:citizens-audio:device:${document.documentElement.dataset.userId || 'anonymous'}`;
        const readAudioDevicePreference = () => {
            try {
                const stored = JSON.parse(window.localStorage.getItem(devicePreferenceKey) || 'null');
                if (stored && typeof stored.id === 'string' && stored.id) {
                    return {id: stored.id, label: typeof stored.label === 'string' ? stored.label : ''};
                }
            } catch (_) {
            }
            return null;
        };
        const saveAudioDevicePreference = (selection) => {
            try {
                if (selection) window.localStorage.setItem(devicePreferenceKey, JSON.stringify(selection));
                else window.localStorage.removeItem(devicePreferenceKey);
            } catch (_) {
            }
        };
        let audioInputDevices = [];
        let selectedAudioDevice = readAudioDevicePreference();

        const resolveSelectedAudioDeviceId = () => {
            // Firefox rotates deviceIds per session unless mic permission is persisted,
            // so fall back to matching the remembered label and adopt the current id.
            if (!selectedAudioDevice) return null;
            if (audioInputDevices.some((device) => device.id === selectedAudioDevice.id)) return selectedAudioDevice.id;
            const byLabel = selectedAudioDevice.label
                ? audioInputDevices.find((device) => device.label && device.label === selectedAudioDevice.label)
                : null;
            if (!byLabel) return null;
            selectedAudioDevice = {id: byLabel.id, label: byLabel.label};
            saveAudioDevicePreference(selectedAudioDevice);
            return byLabel.id;
        };
        const audioDeviceConstraint = () => {
            const id = resolveSelectedAudioDeviceId();
            // `ideal` rather than `exact`: a missing/unplugged device must fall back
            // to the system default instead of failing the whole capture.
            return id ? {ideal: id} : null;
        };
        const renderAudioDeviceMenu = () => {
            if (!deviceMenu || !deviceButton) return;
            const activeId = resolveSelectedAudioDeviceId();
            const entries = [{id: '', label: deviceButton.dataset.labelDefault || 'System default microphone'}];
            audioInputDevices.forEach((device, index) => {
                entries.push({id: device.id, label: device.label || `${deviceButton.dataset.labelUnknown || 'Microphone'} ${index + 1}`});
            });
            deviceMenu.replaceChildren(...entries.map((entry) => {
                const li = document.createElement('li');
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'tw-dropdown-item';
                button.setAttribute('data-citizens-audio-device-option', '');
                button.dataset.deviceId = entry.id;
                button.textContent = entry.label;
                const isActive = entry.id ? entry.id === activeId : !activeId;
                button.classList.toggle('tw-active', isActive);
                if (isActive) button.setAttribute('aria-current', 'true');
                li.appendChild(button);
                return li;
            }));
        };
        const refreshAudioInputDevices = async () => {
            if (!navigator.mediaDevices?.enumerateDevices) return;
            try {
                const devices = await navigator.mediaDevices.enumerateDevices();
                audioInputDevices = devices
                    .filter((device) => device.kind === 'audioinput' && device.deviceId && device.deviceId !== 'default')
                    .map((device) => ({id: device.deviceId, label: device.label || ''}));
            } catch (_) {
                audioInputDevices = [];
            }
            renderAudioDeviceMenu();
        };
        const applyAudioDeviceToRoom = () => {
            // The SDK itself mutates room.options.audioCaptureDefaults in
            // switchActiveDevice, so this is the supported way to control which
            // device future microphone captures use.
            if (!room?.options?.audioCaptureDefaults) return;
            const constraint = audioDeviceConstraint();
            if (constraint) room.options.audioCaptureDefaults.deviceId = constraint;
            else delete room.options.audioCaptureDefaults.deviceId;
        };
        const selectAudioInputDevice = async (deviceId) => {
            const device = audioInputDevices.find((entry) => entry.id === deviceId) || null;
            selectedAudioDevice = device ? {id: device.id, label: device.label} : null;
            saveAudioDevicePreference(selectedAudioDevice);
            applyAudioDeviceToRoom();
            renderAudioDeviceMenu();
            if (!room || room.state !== 'connected') return;
            // setMicrophoneEnabled(false) only mutes the existing track in LiveKit v2,
            // so the capture has to be republished to pick up the new device. While
            // muted the track is dropped silently and recreated on the next unmute.
            const publication = room.localParticipant?.getTrackPublication?.('microphone');
            if (!publication?.track) return;
            try {
                await room.localParticipant.unpublishTrack(publication.track, true);
                if (!muted && isAudioOwner) await syncMicrophonePublication();
            } catch (error) {
                console.warn('Could not switch the microphone device.', error);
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
            if (isMuted) {
                releaseFloor();
                floorAttemptedWhileBlocked = false;
                floorBlockedVoiceEpisode = false;
            }
            syncFloorHeartbeat();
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
                if (muted !== isMuted) await withTimeout(syncMicrophonePublication(), 'Timed out while updating the microphone.');
                syncOwnVoiceActivityTracking();
                setMicrophoneState(isMuted);
                if (joined) applyRoomState(await withTimeout(publishReadyState(true), 'Audio readiness update timed out.'));
            } catch (error) {
                console.warn('Could not update the microphone.', error);
                requestedMuted = muted;
                setMicrophoneState(muted);
            }
        };

        const liveKitCaptureHandlesPrompt = () => roomActive || connecting || room?.state === 'connected';

        const revertMicrophoneAfterPreflightFailure = () => {
            if (requestedMuted || liveKitCaptureHandlesPrompt()) return;
            requestedMuted = true;
            saveMutedPreference(true);
            setMicrophoneState(true);
            const label = configButton.dataset.microphonePermissionFailedLabel;
            if (label) window.showToast?.(label);
        };

        const preflightMicrophonePermission = async () => {
            // While the room is not connected (e.g. still waiting for a second
            // participant), enabling the microphone never reaches getUserMedia, so
            // the browser would otherwise ask for permission in the middle of a
            // later conversation. Asking right after the user's click makes the
            // prompt predictable; the stream is released immediately and LiveKit
            // re-acquires the microphone when the room connects.
            if (requestedMuted || liveKitCaptureHandlesPrompt()) return;
            if (!navigator.mediaDevices?.getUserMedia) {
                console.warn('[citizens-audio] Microphone capture is unavailable in this browser context.');
                revertMicrophoneAfterPreflightFailure();
                return;
            }
            let stream;
            try {
                stream = await navigator.mediaDevices.getUserMedia({audio: true});
            } catch (error) {
                console.warn('[citizens-audio] Microphone permission request failed.', error);
                revertMicrophoneAfterPreflightFailure();
                return;
            }
            stream.getTracks().forEach((track) => track.stop());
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
            syncScreenShareButton();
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

        const getTrackAudioMediaTrack = (track) =>
            track?.mediaStreamTrack || track?.mediaStream?.getAudioTracks?.()[0] || null;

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
            handleOwnVoiceActivity(Boolean(currentPresenceKey && vadSpeakerPresenceKeys.has(currentPresenceKey)));
        };

        const startVoiceActivityTracking = (track, presenceKey) => {
            if (!presenceKey || voiceActivityAnalysers.has(track)) return;
            const mediaTrack = getTrackAudioMediaTrack(track);
            let monitorTrack = mediaTrack;
            let ownsMonitorTrack = false;
            let mediaStream = null;
            if (mediaTrack && typeof mediaTrack.clone === 'function' && typeof MediaStream === 'function') {
                try {
                    monitorTrack = mediaTrack.clone();
                    monitorTrack.enabled = true;
                    ownsMonitorTrack = true;
                    mediaStream = new MediaStream([monitorTrack]);
                } catch (_) {
                    monitorTrack = mediaTrack;
                    ownsMonitorTrack = false;
                }
            }
            if (!mediaStream) mediaStream = getTrackMediaStream(track);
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
                    monitorTrack,
                    ownsMonitorTrack,
                    buffer: new Uint8Array(analyser.fftSize),
                    lastLoudAt: 0,
                });
                ensureVoiceActivityPolling();
            } catch (_) {
                if (ownsMonitorTrack) monitorTrack?.stop?.();
            }
        };

        const syncOwnVoiceActivityTracking = () => {
            const publication = room?.localParticipant?.getTrackPublication?.('microphone');
            if (!publication?.track) return;
            if (requestedMuted) stopVoiceActivityTracking(publication.track);
            else startVoiceActivityTracking(publication.track, currentPresenceKey);
        };

        const stopVoiceActivityTracking = (track) => {
            const entry = voiceActivityAnalysers.get(track);
            if (!entry) return;
            voiceActivityAnalysers.delete(track);
            try {
                entry.source.disconnect();
                entry.analyser.disconnect();
                if (entry.ownsMonitorTrack) entry.monitorTrack?.stop?.();
            } catch (_) {
            }
            if (vadSpeakerPresenceKeys.delete(entry.presenceKey)) syncActiveSpeakers();
            handleOwnVoiceActivity(Boolean(currentPresenceKey && vadSpeakerPresenceKeys.has(currentPresenceKey)));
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

        const hasRemoteScreenShares = () => {
            for (const tile of screenShareTiles.values()) {
                if (!tile.isLocal) return true;
            }
            return false;
        };

        const syncScreenShareIndicatorState = () => {
            const shareIndicatorButton = getShareIndicatorButton();
            if (!shareIndicatorButton) return;
            const open = screenShareOverlayOpen;
            shareIndicatorButton.setAttribute('aria-pressed', String(open));
            const label = open
                ? (shareIndicatorButton.dataset.labelHide || shareIndicatorButton.dataset.label)
                : shareIndicatorButton.dataset.label;
            if (label) {
                shareIndicatorButton.setAttribute('aria-label', label);
                shareIndicatorButton.setAttribute('title', label);
            }
            shareIndicatorButton.querySelector('[data-screen-share-indicator-icon="visible"]')?.classList.toggle('tw-d-none', !open);
            shareIndicatorButton.querySelector('[data-screen-share-indicator-icon="hidden"]')?.classList.toggle('tw-d-none', open);
            const labelTarget = shareIndicatorButton.querySelector('[data-screen-share-indicator-label]');
            if (labelTarget && label) labelTarget.replaceChildren(document.createTextNode(label));
        };

        // The overlay element is hx-preserved so media never detach mid-navigation,
        // but it is only visible inside the meetings module. `screenShareOverlayOpen`
        // stays the logical watch state across routes — publishing continues and the
        // overlay reappears when the user returns to Meetings.
        const applyScreenShareOverlayVisibility = () => {
            if (!screenShareViewing) return;
            shareOverlay.classList.toggle('tw-d-none', !(screenShareOverlayOpen && meetingsPageActive()));
        };

        const updateScreenShareIndicator = () => {
            if (!screenShareViewing) return;
            const hasShares = screenShareTiles.size > 0;
            const shareIndicatorButton = getShareIndicatorButton();
            if (shareIndicatorButton) {
                shareIndicatorButton.classList.toggle('tw-d-none', !hasShares);
            }
            if (!hasRemoteScreenShares()) screenShareSuppressed = false;
            if (screenShareOverlayOpen && !hasShares) {
                screenShareOverlayOpen = false;
            }
            applyScreenShareOverlayVisibility();
            syncScreenShareIndicatorState();
        };

        const openScreenShareOverlay = () => {
            if (!screenShareViewing) return;
            screenShareSuppressed = false;
            screenShareOverlayOpen = true;
            applyScreenShareOverlayVisibility();
            syncScreenShareIndicatorState();
            markAudioActivity();
        };

        const closeScreenShareOverlay = (manual = true) => {
            if (!screenShareViewing) return;
            screenShareOverlayOpen = false;
            applyScreenShareOverlayVisibility();
            syncScreenShareIndicatorState();
            if (manual && hasRemoteScreenShares()) screenShareSuppressed = true;
        };

        const screenShareGesturesEnabled = screenShareViewing &&
            Boolean(window.matchMedia?.('(pointer: fine) and (min-width: 700px)')?.matches);
        const screenShareEdge = 8;
        const screenShareResizeHitSize = 10;
        const screenShareMinWidth = 260;
        const screenShareMinHeight = 180;
        const screenShareResizeCursors = {
            n: 'ns-resize',
            s: 'ns-resize',
            e: 'ew-resize',
            w: 'ew-resize',
            ne: 'nesw-resize',
            sw: 'nesw-resize',
            nw: 'nwse-resize',
            se: 'nwse-resize',
        };
        let screenShareGesture = null;

        const clampScreenSharePosition = (left, top, width, height) => ({
            left: Math.min(Math.max(left, screenShareEdge), Math.max(screenShareEdge, window.innerWidth - width - screenShareEdge)),
            top: Math.min(Math.max(top, screenShareEdge), Math.max(screenShareEdge, window.innerHeight - height - screenShareEdge)),
        });

        const clampScreenShareSize = (width, height) => {
            const maxWidth = Math.max(screenShareMinWidth, window.innerWidth - screenShareEdge * 2);
            const maxHeight = Math.max(screenShareMinHeight, window.innerHeight - screenShareEdge * 2);
            return {
                width: Math.round(Math.min(Math.max(width, screenShareMinWidth), maxWidth)),
                height: Math.round(Math.min(Math.max(height, screenShareMinHeight), maxHeight)),
            };
        };

        const getScreenShareResizeDirection = (event) => {
            if (!screenShareGesturesEnabled) return '';
            const rect = shareOverlay.getBoundingClientRect();
            if (
                event.clientX < rect.left || event.clientX > rect.right ||
                event.clientY < rect.top || event.clientY > rect.bottom
            ) return '';
            const horizontal = event.clientX - rect.left <= screenShareResizeHitSize
                ? 'w'
                : rect.right - event.clientX <= screenShareResizeHitSize
                    ? 'e'
                    : '';
            const vertical = event.clientY - rect.top <= screenShareResizeHitSize
                ? 'n'
                : rect.bottom - event.clientY <= screenShareResizeHitSize
                    ? 's'
                    : '';
            return `${vertical}${horizontal}`;
        };

        const canResizeScreenShareFromEvent = (event) => {
            const button = event.target.closest?.('button');
            return !button || button === shareResizeHandle;
        };

        const setScreenShareResizeCursor = (direction) => {
            if (!direction) {
                delete shareOverlay.dataset.resizeDirection;
                shareOverlay.style.cursor = '';
                return;
            }
            shareOverlay.dataset.resizeDirection = direction;
            shareOverlay.style.cursor = screenShareResizeCursors[direction] || 'nwse-resize';
        };

        const constrainScreenShareLength = (value, minimum, maximum) =>
            Math.round(Math.min(Math.max(value, minimum), Math.max(minimum, maximum)));

        const getResizedScreenShareBox = (origin, direction, dx, dy) => {
            const right = origin.left + origin.width;
            const bottom = origin.top + origin.height;
            let {left, top, width, height} = origin;
            if (direction.includes('e')) {
                width = constrainScreenShareLength(
                    origin.width + dx,
                    screenShareMinWidth,
                    window.innerWidth - screenShareEdge - origin.left,
                );
            } else if (direction.includes('w')) {
                width = constrainScreenShareLength(
                    origin.width - dx,
                    screenShareMinWidth,
                    right - screenShareEdge,
                );
                left = right - width;
            }
            if (direction.includes('s')) {
                height = constrainScreenShareLength(
                    origin.height + dy,
                    screenShareMinHeight,
                    window.innerHeight - screenShareEdge - origin.top,
                );
            } else if (direction.includes('n')) {
                height = constrainScreenShareLength(
                    origin.height - dy,
                    screenShareMinHeight,
                    bottom - screenShareEdge,
                );
                top = bottom - height;
            }
            return {left, top, width, height};
        };

        const applyScreenShareBox = ({left, top, width, height}, {size = false} = {}) => {
            shareOverlay.style.left = `${left}px`;
            shareOverlay.style.top = `${top}px`;
            if (size) {
                shareOverlay.style.setProperty('--tw-ss-width', `${width}px`);
                shareOverlay.style.setProperty('--tw-ss-height', `${height}px`);
            }
        };

        const anchorScreenShareBox = () => {
            const rect = shareOverlay.getBoundingClientRect();
            shareOverlay.style.left = `${rect.left}px`;
            shareOverlay.style.top = `${rect.top}px`;
            shareOverlay.style.right = 'auto';
            shareOverlay.style.bottom = 'auto';
            return {left: rect.left, top: rect.top, width: rect.width, height: rect.height};
        };

        const beginScreenShareGesture = (mode, event, resizeDirection = 'se') => {
            if (!screenShareGesturesEnabled || screenShareGesture) return;
            if (event.isPrimary === false || (event.pointerType === 'mouse' && event.button !== 0)) return;
            const origin = anchorScreenShareBox();
            screenShareGesture = {
                mode,
                resizeDirection,
                pointerId: event.pointerId,
                startX: event.clientX,
                startY: event.clientY,
                origin,
            };
            shareOverlay.setPointerCapture?.(event.pointerId);
            shareOverlay.classList.add('tw-screen-share-overlay--gesture');
            if (mode === 'resize') {
                setScreenShareResizeCursor(resizeDirection);
            } else {
                setScreenShareResizeCursor('');
                shareOverlay.style.cursor = 'grabbing';
            }
            if (mode === 'move') event.preventDefault();
        };

        const onScreenSharePointerMove = (event) => {
            const gesture = screenShareGesture;
            if (!gesture) {
                setScreenShareResizeCursor(canResizeScreenShareFromEvent(event) ? getScreenShareResizeDirection(event) : '');
                return;
            }
            if (gesture.pointerId !== undefined && event.pointerId !== gesture.pointerId) return;
            const dx = event.clientX - gesture.startX;
            const dy = event.clientY - gesture.startY;
            if (gesture.mode === 'move') {
                applyScreenShareBox(clampScreenSharePosition(
                    gesture.origin.left + dx, gesture.origin.top + dy,
                    gesture.origin.width, gesture.origin.height,
                ));
                return;
            }
            applyScreenShareBox(
                getResizedScreenShareBox(gesture.origin, gesture.resizeDirection, dx, dy),
                {size: true},
            );
        };

        const endScreenShareGesture = (event) => {
            const gesture = screenShareGesture;
            if (!gesture || (gesture.pointerId !== undefined && event.pointerId !== gesture.pointerId)) return;
            screenShareGesture = null;
            shareOverlay.classList.remove('tw-screen-share-overlay--gesture');
            setScreenShareResizeCursor('');
            if (gesture.pointerId !== undefined && shareOverlay.hasPointerCapture?.(gesture.pointerId)) {
                shareOverlay.releasePointerCapture(gesture.pointerId);
            }
        };

        const resizeScreenShareBy = (deltaWidth, deltaHeight) => {
            const origin = anchorScreenShareBox();
            const size = clampScreenShareSize(origin.width + deltaWidth, origin.height + deltaHeight);
            applyScreenShareBox({
                ...clampScreenSharePosition(origin.left, origin.top, size.width, size.height),
                width: size.width,
                height: size.height,
            }, {size: true});
        };

        const onScreenShareResizeKeydown = (event) => {
            if (!screenShareGesturesEnabled) return;
            const deltas = {ArrowRight: [1, 0], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowUp: [0, -1]};
            const delta = deltas[event.key];
            if (!delta) return;
            event.preventDefault();
            const step = event.shiftKey ? 48 : 16;
            resizeScreenShareBy(delta[0] * step, delta[1] * step);
        };

        const reclampScreenShareOverlay = () => {
            if (!screenShareGesturesEnabled || shareOverlay.classList.contains('tw-d-none') || shareOverlay.style.left === '') return;
            const rect = shareOverlay.getBoundingClientRect();
            if (shareOverlay.style.getPropertyValue('--tw-ss-width') === '') {
                applyScreenShareBox(clampScreenSharePosition(rect.left, rect.top, rect.width, rect.height));
                return;
            }
            const size = clampScreenShareSize(rect.width, rect.height);
            applyScreenShareBox({
                ...clampScreenSharePosition(rect.left, rect.top, size.width, size.height),
                width: size.width,
                height: size.height,
            }, {size: true});
        };

        const canStartScreenShare = () => {
            if (roomActive) return true;
            if (readyAccountCount !== null) {
                if (joined && readyAccountCount <= 1) return false;
                if (!joined && readyAccountCount === 0) return false;
            }
            return externalPresenceKeys.size > 0;
        };

        const syncScreenShareButton = () => {
            const shareButton = getShareButton();
            if (!shareButton) return;
            shareButton.classList.toggle('tw-d-none', !screenSharePublishing);
            if (!screenSharePublishing) return;
            const unavailable = !sharingScreen && !canStartScreenShare();
            const label = sharingScreen
                ? shareButton.dataset.labelStop
                : unavailable
                    ? shareButton.dataset.labelUnavailable || shareButton.dataset.labelShare
                    : shareButton.dataset.labelShare;
            shareButton.disabled = sharingScreenPending || connecting || joining || unavailable;
            shareButton.setAttribute('aria-label', label);
            shareButton.setAttribute('title', label);
            shareButton.setAttribute('aria-pressed', String(sharingScreen));
            shareButton.classList.toggle('tw-btn-success', sharingScreen);
            shareButton.classList.toggle('tw-btn-primary', !sharingScreen && !unavailable);
            shareButton.classList.toggle('tw-btn-secondary', unavailable);
            shareButton.classList.toggle('tw-disabled', unavailable);
            shareButton.querySelector('[data-screen-share-off]')?.classList.toggle('tw-d-none', sharingScreen || sharingScreenPending);
            shareButton.querySelector('[data-screen-share-on]')?.classList.toggle('tw-d-none', !sharingScreen);
            shareButton.querySelector('[data-screen-share-busy]')?.classList.toggle('tw-d-none', !sharingScreenPending);
            // The visible label stays the short action name — the unavailable state
            // is only flagged on the shared controls hint with a dedicated attribute,
            // never rendered into the fixed-height button. Visibility is the CSS OR
            // of every module's flag, so writers never override each other; the hint
            // text itself is static and owned by the template/transcription module.
            const visibleLabel = sharingScreen ? shareButton.dataset.labelStop : shareButton.dataset.labelShare;
            const shareLabelTarget = shareButton.querySelector('[data-screen-share-label]');
            if (shareLabelTarget) shareLabelTarget.replaceChildren(document.createTextNode(visibleLabel));
            document.querySelectorAll('[data-meeting-controls-hint]').forEach((hint) => {
                hint.toggleAttribute('data-screen-share-unavailable', unavailable);
            });
        };

        const createScreenShareTile = (label, isLocal) => {
            const tile = document.createElement('div');
            tile.className = 'tw-screen-share-tile';
            const videoZoom = {scale: 1, x: 0, y: 0, pointers: new Map(), pinch: null, pan: null};

            const applyVideoZoom = () => {
                const video = tile.querySelector('.tw-screen-share-video');
                if (!video) return;
                const maxX = video.clientWidth * (videoZoom.scale - 1) / 2;
                const maxY = video.clientHeight * (videoZoom.scale - 1) / 2;
                videoZoom.x = Math.min(Math.max(videoZoom.x, -maxX), maxX);
                videoZoom.y = Math.min(Math.max(videoZoom.y, -maxY), maxY);
                if (videoZoom.scale <= 1) {
                    videoZoom.scale = 1;
                    videoZoom.x = 0;
                    videoZoom.y = 0;
                    video.style.transform = '';
                    tile.classList.remove('tw-screen-share-tile--zoomed');
                    return;
                }
                video.style.transform = `translate(${videoZoom.x}px, ${videoZoom.y}px) scale(${videoZoom.scale})`;
                tile.classList.add('tw-screen-share-tile--zoomed');
            };

            const getPointerCenter = () => {
                const points = Array.from(videoZoom.pointers.values());
                return {
                    x: points.reduce((sum, point) => sum + point.x, 0) / points.length,
                    y: points.reduce((sum, point) => sum + point.y, 0) / points.length,
                };
            };
            const getPointerDistance = () => {
                const points = Array.from(videoZoom.pointers.values());
                return Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y);
            };

            tile.addEventListener('pointerdown', (event) => {
                if (document.fullscreenElement !== tile || event.target.closest?.('button')) return;
                event.preventDefault();
                event.stopPropagation();
                tile.setPointerCapture?.(event.pointerId);
                videoZoom.pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
                if (videoZoom.pointers.size >= 2) {
                    const center = getPointerCenter();
                    videoZoom.pinch = {
                        distance: Math.max(1, getPointerDistance()),
                        scale: videoZoom.scale,
                        x: videoZoom.x,
                        y: videoZoom.y,
                        center,
                    };
                    videoZoom.pan = null;
                } else if (videoZoom.scale > 1) {
                    videoZoom.pan = {x: event.clientX, y: event.clientY, offsetX: videoZoom.x, offsetY: videoZoom.y};
                }
            });
            tile.addEventListener('pointermove', (event) => {
                if (!videoZoom.pointers.has(event.pointerId) || document.fullscreenElement !== tile) return;
                videoZoom.pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
                if (videoZoom.pointers.size >= 2 && videoZoom.pinch) {
                    const center = getPointerCenter();
                    videoZoom.scale = Math.min(4, Math.max(1, videoZoom.pinch.scale * getPointerDistance() / videoZoom.pinch.distance));
                    videoZoom.x = videoZoom.pinch.x + center.x - videoZoom.pinch.center.x;
                    videoZoom.y = videoZoom.pinch.y + center.y - videoZoom.pinch.center.y;
                    applyVideoZoom();
                } else if (videoZoom.pointers.size === 1 && videoZoom.pan && videoZoom.scale > 1) {
                    videoZoom.x = videoZoom.pan.offsetX + event.clientX - videoZoom.pan.x;
                    videoZoom.y = videoZoom.pan.offsetY + event.clientY - videoZoom.pan.y;
                    applyVideoZoom();
                }
            });
            const endVideoZoomPointer = (event) => {
                if (!videoZoom.pointers.has(event.pointerId)) return;
                videoZoom.pointers.delete(event.pointerId);
                videoZoom.pinch = null;
                videoZoom.pan = null;
                if (videoZoom.pointers.size === 1 && videoZoom.scale > 1) {
                    const [point] = videoZoom.pointers.values();
                    videoZoom.pan = {x: point.x, y: point.y, offsetX: videoZoom.x, offsetY: videoZoom.y};
                }
            };
            ['pointerup', 'pointercancel', 'lostpointercapture'].forEach((type) => {
                tile.addEventListener(type, endVideoZoomPointer);
            });
            tile.resetScreenShareZoom = () => {
                videoZoom.scale = 1;
                videoZoom.x = 0;
                videoZoom.y = 0;
                videoZoom.pointers.clear();
                videoZoom.pinch = null;
                videoZoom.pan = null;
                applyVideoZoom();
            };

            const bar = document.createElement('div');
            bar.className = 'tw-screen-share-tile-bar';
            const name = document.createElement('span');
            name.className = 'tw-screen-share-name';
            const selfLabel = shareOverlay?.dataset.selfLabel || '';
            name.textContent = isLocal && selfLabel ? `${label} (${selfLabel})` : label;
            const fullscreenButton = document.createElement('button');
            fullscreenButton.type = 'button';
            fullscreenButton.className = 'tw-screen-share-fullscreen';
            fullscreenButton.innerHTML = '<i class="fas fa-expand" aria-hidden="true"></i>';
            const fullscreenLabel = shareOverlay?.dataset.fullscreenLabel || '';
            if (fullscreenLabel) {
                fullscreenButton.setAttribute('aria-label', fullscreenLabel);
                fullscreenButton.title = fullscreenLabel;
            }
            fullscreenButton.addEventListener('click', (event) => {
                event.stopPropagation();
                try {
                    if (document.fullscreenElement) {
                        document.exitFullscreen?.()?.catch?.(() => {});
                    } else {
                        tile.requestFullscreen?.()?.catch?.(() => {});
                    }
                } catch (_) {
                }
            });
            bar.append(name, fullscreenButton);
            tile.appendChild(bar);
            return {root: tile, isLocal};
        };

        const attachScreenShareVideo = (track, tile) => {
            const attached = track.attach();
            const video = Array.isArray(attached) ? attached[0] : attached;
            if (!video) return;
            video.className = 'tw-screen-share-video';
            video.autoplay = true;
            video.playsInline = true;
            video.muted = true;
            tile.root.insertBefore(video, tile.root.firstChild);
            tile.video = video;
        };

        const getParticipantTileLabel = (participant) => {
            const name = typeof participant?.name === 'string' ? participant.name.trim() : '';
            return name || shareOverlay?.dataset.unknownLabel || '';
        };

        const getOwnDisplayName = () =>
            document.getElementById('current-user-display-name')?.textContent?.trim() || shareOverlay?.dataset.selfLabel || '';

        const getScreenShareClaimKey = (participant, track) =>
            participant?.sid || participant?.identity || track?.sid || track;

        const maybeYieldScreenShare = () => {
            if (!sharingScreen || sharingScreenPending || !room || room.state !== 'connected' || !myScreenShareStartedAt) return;
            const mySid = room.localParticipant?.sid || room.localParticipant?.identity || '';
            for (const claim of remoteScreenShareClaims.values()) {
                const delta = claim.seenAt - myScreenShareStartedAt;
                const contested = mySid !== '' && Math.abs(delta) <= SCREEN_SHARE_TAKEOVER_GRACE_MS;
                if (delta > SCREEN_SHARE_TAKEOVER_GRACE_MS || (contested && claim.sid > mySid)) {
                    const note = shareOverlay?.dataset.takeoverNote;
                    if (note) window.showToast?.(`${claim.label} ${note}`.trim());
                    void stopScreenShare();
                    return;
                }
            }
        };

        const addScreenShareTile = (key, track, label, isLocal) => {
            if (!screenShareViewing) return;
            const replacedRemoteTile = !isLocal && screenShareTiles.get(key) && !screenShareTiles.get(key).isLocal;
            const hadRemoteShares = hasRemoteScreenShares() || replacedRemoteTile;
            removeScreenShareTile(key);
            const tile = createScreenShareTile(label, isLocal);
            attachScreenShareVideo(track, tile);
            screenShareTiles.set(key, tile);
            shareGrid.appendChild(tile.root);
            if (!hadRemoteShares && hasRemoteScreenShares() && !screenShareSuppressed) {
                openScreenShareOverlay();
            }
            updateScreenShareIndicator();
            markAudioActivity();
        };

        const removeScreenShareTile = (key) => {
            const tile = screenShareTiles.get(key);
            if (!tile) return;
            screenShareTiles.delete(key);
            try {
                tile.video?.pause?.();
            } catch (_) {
            }
            tile.root.remove();
            updateScreenShareIndicator();
        };

        const stopScreenShareCapture = () => {
            screenShareTracks.forEach((track) => {
                try {
                    if (typeof track?.stop === 'function') track.stop();
                    else track?.mediaStreamTrack?.stop?.();
                } catch (_) {
                }
            });
            screenShareTracks = [];
        };

        const clearScreenShareConnectionState = () => {
            screenShareTiles.forEach((tile) => {
                try {
                    tile.video?.pause?.();
                } catch (_) {
                }
                tile.root.remove();
            });
            screenShareTiles.clear();
            remoteScreenShareClaims.clear();
            myScreenShareStartedAt = 0;
            screenShareOverlayOpen = false;
            shareOverlay?.classList.add('tw-d-none');
            updateScreenShareIndicator();
            syncScreenShareButton();
        };

        const resetScreenShareState = () => {
            screenShareCaptureEpoch += 1;
            sharingScreen = false;
            sharingScreenPending = false;
            screenShareSuppressed = false;
            clearScreenShareConnectionState();
            stopScreenShareCapture();
        };

        const hookScreenShareTrackEnded = (track) => {
            if (track?.kind !== 'video') return;
            const mediaTrack = track?.mediaStreamTrack;
            if (!mediaTrack || mediaTrack.__wkScreenShareEndedHooked || typeof mediaTrack.addEventListener !== 'function') return;
            mediaTrack.__wkScreenShareEndedHooked = true;
            mediaTrack.addEventListener('ended', () => {
                if (!sharingScreen) return;
                console.warn('[citizens-audio] Screen share track ended; stopping screen sharing.');
                sharingScreen = false;
                void stopScreenShare();
            });
        };

        const publishScreenShareTracks = async (targetRoom) => {
            if (!targetRoom || targetRoom.state !== 'connected' || !screenShareTracks.length) return false;
            const participant = targetRoom.localParticipant;
            if (!participant || typeof participant.publishTrack !== 'function') return false;
            await withTimeout(
                Promise.all(screenShareTracks.map((track) => (
                    track?.kind === 'video'
                        ? participant.publishTrack(track, SCREEN_SHARE_PUBLISH_OPTIONS)
                        : participant.publishTrack(track)
                ))),
                'Screen share publish timed out.',
            );
            return true;
        };

        const unpublishScreenShareTracks = async (targetRoom) => {
            const participant = targetRoom?.localParticipant;
            if (!targetRoom || targetRoom.state !== 'connected' || !participant || typeof participant.unpublishTrack !== 'function') return;
            await Promise.all(screenShareTracks.map((track) => participant.unpublishTrack(track, true)));
        };

        const startScreenShare = async () => {
            if (!screenSharePublishing || !room || room.state !== 'connected' || sharingScreen || sharingScreenPending) return false;
            const captureRoom = room;
            const captureEpoch = screenShareCaptureEpoch;
            if (typeof captureRoom.localParticipant?.createScreenTracks !== 'function') return false;
            sharingScreenPending = true;
            syncScreenShareButton();
            markAudioActivity();
            let createdTracks = [];
            try {
                const browser = window.LivekitClient?.getBrowser?.();
                const safari17ResolutionBug = browser?.name === 'Safari' && typeof browser.version === 'string' && browser.version.startsWith('17.');
                const captureOptions = {
                    audio: {restrictOwnAudio: true},
                    systemAudio: 'include',
                    contentHint: 'detail',
                };
                if (!safari17ResolutionBug) captureOptions.resolution = SCREEN_SHARE_CAPTURE_RESOLUTION;
                createdTracks = await withTimeout(
                    captureRoom.localParticipant.createScreenTracks(captureOptions),
                    'Screen share request timed out.',
                );
                if (!createdTracks.some((track) => track?.kind === 'video')) throw new Error('Screen share was not started.');
                screenShareTracks = createdTracks;
                screenShareTracks.forEach(hookScreenShareTrackEnded);
                if (captureEpoch !== screenShareCaptureEpoch) {
                    stopScreenShareCapture();
                    return false;
                }
                sharingScreen = true;
                if (room === captureRoom && room?.state === 'connected') {
                    const published = await publishScreenShareTracks(captureRoom);
                    if (!published) throw new Error('Screen share was not published.');
                }
                return true;
            } catch (error) {
                const publishInterrupted = sharingScreen && captureEpoch === screenShareCaptureEpoch && (room !== captureRoom || captureRoom.state !== 'connected');
                if (publishInterrupted) {
                    console.warn('[citizens-audio] Initial screen share publish interrupted by room reconnect; will republish after reconnect.');
                    return true;
                }
                sharingScreen = false;
                screenShareTracks = createdTracks;
                await unpublishScreenShareTracks(captureRoom).catch(() => {});
                stopScreenShareCapture();
                console.warn('Could not start screen sharing.', error);
                return false;
            } finally {
                sharingScreenPending = false;
                syncScreenShareButton();
            }
        };

        const stopScreenShare = async () => {
            if (!screenSharePublishing || sharingScreenPending || (!sharingScreen && !screenShareTracks.length)) return;
            sharingScreenPending = true;
            sharingScreen = false;
            syncScreenShareButton();
            const targetRoom = room;
            try {
                await withTimeout(unpublishScreenShareTracks(targetRoom), 'Screen share stop timed out.');
            } catch (error) {
                console.warn('Could not stop screen sharing.', error);
            } finally {
                stopScreenShareCapture();
                sharingScreenPending = false;
                myScreenShareStartedAt = 0;
                removeScreenShareTile(LOCAL_SCREEN_SHARE_TILE_KEY);
                syncScreenShareButton();
            }
        };

        const republishScreenShareAfterConnect = async () => {
            if (!sharingScreen || sharingScreenPending || !room || room.state !== 'connected') return;
            const videoTrack = screenShareTracks.find((track) => track?.kind === 'video');
            if (!videoTrack || videoTrack.mediaStreamTrack?.readyState !== 'live') {
                console.warn('[citizens-audio] Screen share capture ended before republication; clearing screen sharing.');
                sharingScreen = false;
                stopScreenShareCapture();
                removeScreenShareTile(LOCAL_SCREEN_SHARE_TILE_KEY);
                syncScreenShareButton();
                return;
            }
            screenShareTracks = screenShareTracks.filter((track) => track?.mediaStreamTrack?.readyState !== 'ended');
            sharingScreenPending = true;
            syncScreenShareButton();
            const targetRoom = room;
            try {
                const published = await publishScreenShareTracks(targetRoom);
                if (!published) throw new Error('Screen share was not republished.');
                if (room === targetRoom && targetRoom.state === 'connected') myScreenShareStartedAt = Date.now();
                console.warn('[citizens-audio] Republished screen sharing after reconnect.');
            } catch (error) {
                const publishInterrupted = sharingScreen && (room !== targetRoom || targetRoom.state !== 'connected');
                if (publishInterrupted) {
                    console.warn('[citizens-audio] Screen share republication interrupted by room reconnect; will retry after reconnect.', error);
                    return;
                }
                console.warn('[citizens-audio] Could not republish screen sharing after reconnect.', error);
                sharingScreen = false;
                stopScreenShareCapture();
                removeScreenShareTile(LOCAL_SCREEN_SHARE_TILE_KEY);
            } finally {
                sharingScreenPending = false;
                syncScreenShareButton();
            }
        };

        const toggleScreenShare = async () => {
            if (!joined) {
                await joinLocalSession();
                if (!joined) return;
            }
            if (sharingScreen) {
                await stopScreenShare();
                return;
            }
            await connect();
            await startScreenShare();
        };

        const leaveLocalSession = () => {
            const generation = joinedGeneration;
            if (joined) releaseFloor();
            stopFloorParticipation();
            if (joined) void publishReadyState(false, false, generation).catch(() => {});
            joinedGeneration = null;
            setJoinState(false);
            setControlsDisabled(false);
            clearSavedSession();
            window.clearTimeout(retryTimer);
            retryTimer = null;
            window.clearTimeout(roomTeardownTimer);
            roomTeardownTimer = null;
            window.clearTimeout(idleDisconnectTimer);
            idleDisconnectTimer = null;
            resetVoiceActivity();
            resetScreenShareState();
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

        const cancelSoloMicAutoMute = () => {
            window.clearTimeout(soloMicAutoMuteTimer);
            soloMicAutoMuteTimer = null;
        };

        const syncSoloMicAutoMute = (microphoneStates) => {
            let otherMicrophoneEnabled = false;
            microphoneStates.forEach((enabled, key) => {
                if (key !== currentPresenceKey && enabled === true) otherMicrophoneEnabled = true;
            });
            const solo = joined && !muted && !otherMicrophoneEnabled;
            if (!solo) {
                cancelSoloMicAutoMute();
                return;
            }
            if (soloMicAutoMuteTimer !== null) return;
            soloMicAutoMuteTimer = window.setTimeout(() => {
                soloMicAutoMuteTimer = null;
                void applyMutedPreference(true);
                const label = configButton.dataset.microphoneAutoMutedLabel;
                if (label) window.showToast?.(label);
            }, SOLO_MIC_AUTO_MUTE_MS);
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
                const floorOwner = enabled && floorIsActive() && floorSpeakerKey === presenceKey;
                const floorBlocked = enabled && floorIsActive() && floorSpeakerKey !== presenceKey;
                const visual = !enabled ? 'off' : floorOwner ? 'floor' : floorBlocked ? 'blocked' : 'on';
                const label = visual === 'floor'
                    ? marker.dataset.labelFloor || marker.dataset.labelOn
                    : visual === 'blocked'
                        ? marker.dataset.labelBlocked || marker.dataset.labelOff
                        : enabled
                            ? marker.dataset.labelOn
                            : marker.dataset.labelOff;
                marker.classList.toggle('tw-d-none', !present || !stateKnown);
                marker.classList.toggle('tw-text-success', visual === 'on' || visual === 'floor');
                marker.classList.toggle('tw-text-warning', visual === 'blocked');
                marker.classList.toggle('tw-text-danger', visual === 'off');
                marker.setAttribute('aria-label', label);
                marker.setAttribute('title', label);
                marker.querySelector('[data-voice-microphone-enabled]')?.classList.toggle('tw-d-none', visual !== 'on');
                marker.querySelector('[data-voice-microphone-muted]')?.classList.toggle('tw-d-none', visual !== 'off');
                marker.querySelector('[data-voice-microphone-floor]')?.classList.toggle('tw-d-none', visual !== 'floor');
                marker.querySelector('[data-voice-microphone-blocked]')?.classList.toggle('tw-d-none', visual !== 'blocked');
                marker.classList.toggle('tw-voice-speaking', activeSpeakerPresenceKeys.has(presenceKey));
            });
            getMuteButtons().forEach((button) => {
                button.classList.toggle('tw-animate-pulse', listenerUserIds.size > 0);
            });
            syncSoloMicAutoMute(microphoneStates);
            updateVoiceQualityMarkers();
        };

        const stopNonScreenShareLocalTracks = (targetRoom) => {
            const publications = targetRoom?.localParticipant?.trackPublications;
            if (!publications || typeof publications.forEach !== 'function') return;
            publications.forEach((publication) => {
                const track = publication?.track;
                if (!track || screenShareTracks.includes(track)) return;
                try {
                    track.stop?.();
                } catch (_) {
                }
            });
        };

        const disconnectRoomPreservingScreenShare = (targetRoom, source) => {
            if (!targetRoom) return;
            console.warn(`[citizens-audio] Transient room disconnect requested by ${source}; preserving live screen share tracks.`);
            stopNonScreenShareLocalTracks(targetRoom);
            targetRoom.disconnect?.(false);
        };

        const cancelRoomTeardown = () => {
            window.clearTimeout(roomTeardownTimer);
            roomTeardownTimer = null;
        };

        const disconnectLocalRoom = () => {
            cancelRoomTeardown();
            roomActivationGeneration += 1;
            window.clearTimeout(retryTimer);
            retryTimer = null;
            resetAudioQuality();
            clearScreenShareConnectionState();
            const activeRoom = room;
            room = null;
            disconnectRoomPreservingScreenShare(activeRoom, 'applyRoomState');
            resetVoiceActivity();
            setControlsDisabled(false);
            setMicrophoneState(joined ? requestedMuted : true);
            updatePresence();
        };

        const scheduleRoomTeardown = () => {
            if (roomTeardownTimer) return;
            roomTeardownTimer = window.setTimeout(() => {
                roomTeardownTimer = null;
                if (roomActive) return;
                console.warn('[citizens-audio] applyRoomState room_active=false persisted; disconnecting local room after grace.');
                disconnectLocalRoom();
            }, roomInactiveGraceMs);
        };

        const applyRoomState = (state) => {
            if (typeof state?.room_active !== 'boolean') return;
            if (Number.isInteger(state.ready_account_count)) readyAccountCount = state.ready_account_count;
            const changed = roomActive !== state.room_active;
            roomActive = state.room_active;
            if (changed && roomActive) roomActivationGeneration += 1;
            if (!roomActive) {
                if (changed || room || retryTimer) scheduleRoomTeardown();
            } else {
                cancelRoomTeardown();
                if (joined && room?.state !== 'connected') void connect();
            }
            syncScreenShareButton();
            syncScreenWakeLock();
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

        const connectToRoom = async () => {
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
                // Ownership comes from the token endpoint response. When the
                // server does not report it (older backend), fall back to the
                // pre-ownership behavior of treating every session as owner.
                isAudioOwner = credentials.is_owner !== false;
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                if (!Number.isInteger(tokenGeneration) || tokenGeneration !== joinedGeneration) {
                    applyDisconnectGeneration(Number.isInteger(tokenGeneration) ? tokenGeneration : latestDisconnectGeneration + 1);
                    return;
                }
                requestedMuted = await withTimeout(resolveMutedPreference(credentials), 'Audio preference request timed out.');
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                saveMutedPreference(requestedMuted);
                currentPresenceKey = /^[a-f0-9]{32}$/.test(credentials.presence_key || '') ? credentials.presence_key : '';
                applyFloorState(credentials.floor);
                const sdk = await withTimeout(loadLiveKitSdk(), 'LiveKit SDK load timed out.');
                if (!joined || !roomActive || activationAtStart !== roomActivationGeneration || generationAtStart !== joinedGeneration) return;
                const captureOptions = resolveCaptureOptions(credentials.capture_options);
                const deviceConstraint = audioDeviceConstraint();
                if (deviceConstraint) captureOptions.deviceId = deviceConstraint;
                room = new sdk.Room({audioCaptureDefaults: captureOptions, adaptiveStream: true, dynacast: true});
                room
                    .on(sdk.RoomEvent.TrackSubscribed, (track, publication, participant) => {
                        const participantPresenceKey = getParticipantPresenceKey(participant);
                        const source = publication?.source || track?.source || '';
                        if (track.kind === 'video' && source === TRACK_SOURCE_SCREEN_SHARE) {
                            const label = getParticipantTileLabel(participant);
                            remoteScreenShareClaims.set(getScreenShareClaimKey(participant, track), {
                                seenAt: Date.now(),
                                sid: participant?.sid || participant?.identity || '',
                                label,
                            });
                            addScreenShareTile(participant?.identity || track, track, label, false);
                            maybeYieldScreenShare();
                            return;
                        }
                        // If this session is not the audio owner, do not play any audio tracks
                        // (neither our own nor remote participants'). The owner session handles
                        // microphone publication and remote audio playback.
                        if (!isAudioOwner && track.kind === 'audio') {
                            return;
                        }
                        if (track.kind !== 'audio') return;
                        if (source === TRACK_SOURCE_SCREEN_SHARE_AUDIO) {
                            const attachedShareAudio = track.attach();
                            const shareAudioElements = Array.isArray(attachedShareAudio) ? attachedShareAudio : [attachedShareAudio];
                            shareAudioElements.forEach((audio) => {
                                audio.autoplay = true;
                                audio.setAttribute('playsinline', '');
                                tracksContainer.appendChild(audio);
                                playAudio(audio);
                            });
                            return;
                        }
                        if (currentPresenceKey && participantPresenceKey === currentPresenceKey) return;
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
                    .on(sdk.RoomEvent.TrackUnsubscribed, (track, publication, participant) => {
                        const source = publication?.source || track?.source || '';
                        if (source === TRACK_SOURCE_SCREEN_SHARE) {
                            remoteScreenShareClaims.delete(getScreenShareClaimKey(participant, track));
                            removeScreenShareTile(participant?.identity || track);
                            return;
                        }
                        if (source === TRACK_SOURCE_SCREEN_SHARE_AUDIO) {
                            track.detach().forEach((audio) => {
                                pendingAudio.delete(audio);
                                audio.remove();
                            });
                            return;
                        }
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
                    .on(sdk.RoomEvent.Disconnected, (reason) => {
                        console.warn('[citizens-audio] LiveKit room disconnected.', reason || 'unknown reason');
                        resetAudioQuality();
                        clearScreenShareConnectionState();
                        setControlsDisabled(false);
                        setJoinState(joined);
                        resetVoiceActivity();
                        setMicrophoneState(joined ? requestedMuted : true);
                        updatePresence();
                        scheduleReconnect();
                    });
                if (sdk.RoomEvent.Reconnected) {
                    room.on(sdk.RoomEvent.Reconnected, scheduleMicrophoneCaptureRecovery);
                }
                if (sdk.RoomEvent.LocalTrackPublished) {
                    room.on(sdk.RoomEvent.LocalTrackPublished, (publication) => {
                        const source = publication?.source || '';
                        if (source === TRACK_SOURCE_SCREEN_SHARE && publication.track?.kind === 'video' && sharingScreen) {
                            myScreenShareStartedAt = Date.now();
                            sharingScreenPending = false;
                            syncScreenShareButton();
                            addScreenShareTile(LOCAL_SCREEN_SHARE_TILE_KEY, publication.track, getOwnDisplayName(), true);
                            maybeYieldScreenShare();
                        }
                        if (source !== TRACK_SOURCE_SCREEN_SHARE_AUDIO && (publication?.kind === 'audio' || publication?.source === sdk.Track?.Source?.Microphone)) {
                            syncOwnVoiceActivityTracking();
                            notifyTranscriptionMic();
                            // Device labels only become readable once mic capture was
                            // granted in this session, so refresh the picker entries now.
                            void refreshAudioInputDevices();
                        }
                    });
                }
                if (sdk.RoomEvent.LocalTrackUnpublished) {
                    room.on(sdk.RoomEvent.LocalTrackUnpublished, (publication) => {
                        stopVoiceActivityTracking(publication?.track);
                        if (publication?.source !== TRACK_SOURCE_SCREEN_SHARE) notifyTranscriptionMic();
                        if (publication?.source === TRACK_SOURCE_SCREEN_SHARE) {
                            myScreenShareStartedAt = 0;
                            removeScreenShareTile(LOCAL_SCREEN_SHARE_TILE_KEY);
                            syncScreenShareButton();
                        }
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
                    disconnectRoomPreservingScreenShare(room, 'stale connection activation');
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
                    syncOwnVoiceActivityTracking();
                }
                updatePresence();
                scheduleIdleDisconnect();
                try {
                    await withTimeout(syncMicrophonePublication(), 'Timed out while setting the initial microphone state.');
                    setMicrophoneState(requestedMuted);
                } catch (error) {
                    console.warn('Could not set the initial microphone state.', error);
                    requestedMuted = true;
                    setMicrophoneState(true);
                }
                await republishScreenShareAfterConnect();
            } catch (_) {
                resetAudioQuality();
                if (room) {
                    disconnectRoomPreservingScreenShare(room, 'connection failure');
                    room = null;
                }
                resetVoiceActivity();
                setJoinState(joined);
                setMicrophoneState(joined ? requestedMuted : true);
                updatePresence();
                scheduleReconnect();
            } finally {
                connecting = false;
                syncScreenShareButton();
                if (joined && roomActive && room?.state !== 'connected') scheduleReconnect();
            }
        };

        const connect = () => {
            if (connectPromise) return connectPromise;
            if (!joined || !roomActive || leavingPage || room?.state === 'connected') return Promise.resolve();
            connectPromise = connectToRoom().finally(() => {
                connectPromise = null;
            });
            return connectPromise;
        };

        document.addEventListener('click', async (event) => {
            const deviceOption = event.target.closest('[data-citizens-audio-device-option]');
            if (deviceOption) {
                void selectAudioInputDevice(deviceOption.dataset.deviceId || '');
                return;
            }

            const joinButton = event.target.closest('[data-citizens-audio-join]');
            if (joinButton) {
                if (joined) void leaveAllSessions();
                else void joinLocalSession();
                return;
            }

            const shareClick = event.target.closest('[data-citizens-screen-share]');
            if (shareClick) {
                if (shareClick.disabled) return;
                void toggleScreenShare();
                return;
            }
            const shareIndicatorClick = event.target.closest('[data-citizens-screen-share-indicator]');
            if (shareIndicatorClick) {
                if (screenShareOverlayOpen) closeScreenShareOverlay(true);
                else openScreenShareOverlay();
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
                        void preflightMicrophonePermission();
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
                if (!nextMuted) void preflightMicrophonePermission();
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
            const roomState = !Array.isArray(detail) && detail && typeof detail === 'object'
                ? {
                    room_active: typeof detail.room_active === 'boolean' ? detail.room_active : detail.roomActive,
                    ready_account_count: Number.isInteger(detail.ready_account_count) ? detail.ready_account_count : detail.readyAccountCount,
                }
                : {};
            applyRoomState(roomState);
            updatePresence();
            syncScreenShareButton();
        });
        document.addEventListener('wk:citizens-audio-mic-sync', notifyTranscriptionMic);
        document.addEventListener('wk:citizens-audio-room-state', (event) => {
            applyRoomState(event.detail);
        });
        document.addEventListener('wk:citizens-audio-floor', (event) => {
            applyFloorState(event.detail);
        });
        document.addEventListener('wk:shared-websocket-open', () => {
            void syncMutedPreference();
        });

        window.addEventListener('pagehide', () => {
            leavingPage = true;
            releaseScreenWakeLock();
            cancelSoloMicAutoMute();
            window.clearTimeout(microphoneRecoveryTimer);
            microphoneRecoveryTimer = null;
            saveJoinedSession();
            document.dispatchEvent(new CustomEvent('wk:citizens-audio-mic', {detail: {track: null, active: false}}));
            if (joined) releaseFloor({keepalive: true});
            stopFloorParticipation();
            if (joined) void publishReadyState(true, true).catch(() => {});
            window.clearTimeout(restoreRetryTimer);
            restoreRetryTimer = null;
            window.clearTimeout(retryTimer);
            retryTimer = null;
            window.clearTimeout(roomTeardownTimer);
            roomTeardownTimer = null;
            resetAudioQuality();
            resetScreenShareState();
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
            if (document.hidden) {
                syncScreenWakeLock();
                return;
            }
            syncScreenWakeLock();
            retryAudioPlayback();
            scheduleMicrophoneCaptureRecovery();
            if (joined && !leavingPage) {
                if (!voiceActivity && Date.now() - lastActivityAt >= audioInactivityTimeoutMs) {
                    leaveLocalSession();
                    return;
                }
                void publishReadyState(true).then(applyRoomState).catch(() => {});
            }
            scheduleIdleDisconnect();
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
            retryAudioPlayback();
            syncScreenShareButton();
            updateScreenShareIndicator();
            applyScreenShareOverlayVisibility();
        });
        ['click', 'input', 'keydown', 'pointerdown', 'scroll'].forEach((eventName) => {
            window.addEventListener(eventName, markAudioActivity, {capture: true, passive: true});
        });
        window.setInterval(retryAudioPlayback, 5000);
        window.setInterval(() => {
            if (joined && !leavingPage) {
                if (sharingScreen || screenShareOverlayOpen) markAudioActivity();
                void publishReadyState(true).then(applyRoomState).catch(() => {});
            }
        }, 30000);
        shareCloseButton?.addEventListener('click', () => closeScreenShareOverlay(true));
        if (screenShareViewing) {
            const shareHeader = shareOverlay.querySelector('.tw-screen-share-header');
            shareHeader?.addEventListener('pointerdown', (event) => {
                if (event.target.closest('button')) return;
                const resizeDirection = getScreenShareResizeDirection(event);
                beginScreenShareGesture(resizeDirection ? 'resize' : 'move', event, resizeDirection);
            });
            shareResizeHandle?.addEventListener('pointerdown', (event) => beginScreenShareGesture('resize', event, 'se'));
            shareResizeHandle?.addEventListener('keydown', onScreenShareResizeKeydown);
            shareOverlay.addEventListener('pointerdown', (event) => {
                if (screenShareGesture || !canResizeScreenShareFromEvent(event)) return;
                const resizeDirection = getScreenShareResizeDirection(event);
                if (resizeDirection) beginScreenShareGesture('resize', event, resizeDirection);
            });
            shareOverlay.addEventListener('pointermove', onScreenSharePointerMove);
            shareOverlay.addEventListener('pointerleave', () => {
                if (!screenShareGesture) setScreenShareResizeCursor('');
            });
            shareOverlay.addEventListener('pointerup', endScreenShareGesture);
            shareOverlay.addEventListener('pointercancel', endScreenShareGesture);
            shareOverlay.addEventListener('lostpointercapture', endScreenShareGesture);
            window.addEventListener('resize', reclampScreenShareOverlay);
            document.addEventListener('fullscreenchange', () => {
                const activeElement = document.fullscreenElement;
                screenShareTiles.forEach((entry) => {
                    if (activeElement !== entry.root) entry.root.resetScreenShareZoom?.();
                    const button = entry.root?.querySelector?.('.tw-screen-share-fullscreen');
                    if (!button) return;
                    const active = activeElement === entry.root;
                    const icon = button.querySelector('i');
                    icon?.classList.toggle('fa-expand', !active);
                    icon?.classList.toggle('fa-compress', active);
                    const label = active ? shareOverlay?.dataset.fullscreenExitLabel : shareOverlay?.dataset.fullscreenLabel;
                    if (label) {
                        button.setAttribute('aria-label', label);
                        button.setAttribute('title', label);
                    }
                });
            });
        }
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape' && screenShareOverlayOpen && meetingsPageActive()) closeScreenShareOverlay(true);
        });
        setJoinState(false);
        setJoinControlsDisabled(false);
        setMicrophoneState(true);
        setControlsDisabled(false);
        syncScreenShareButton();
        if (deviceButton && navigator.mediaDevices?.enumerateDevices) {
            document.getElementById('citizens-audio-device-dropdown')?.classList.remove('tw-d-none');
            void refreshAudioInputDevices();
            navigator.mediaDevices.addEventListener?.('devicechange', () => void refreshAudioInputDevices());
        }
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
        const {normalizeSearchQuery, matchesSearchText} = window.wkCitizensListHelpers;
        const q = normalizeSearchQuery(searchInput ? searchInput.value : '');
        const rows = listView ? listView.querySelectorAll('.tw-user-row') : [];
        const cards = gridView ? gridView.querySelectorAll('.tw-citizen-card') : [];
        let visible = 0;

        rows.forEach(row => {
            const match = matchesSearchText(row.dataset.search, q);
            row.classList.toggle('tw-d-none', !match);
            if (match) visible++;
        });
        cards.forEach(card => {
            const match = matchesSearchText(card.dataset.search, q);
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
