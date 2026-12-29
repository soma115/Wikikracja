/**
 * On-device Polish dictation for chat composers, powered by TinyASR.
 *
 * Audio is captured only after the user presses the microphone button and is
 * processed in a Worker. The WASM runtime and models are version-pinned and
 * cached by the browser; no audio is uploaded. The shared engine lives in
 * common/js/tinyasr.js.
 */
import * as tinyasr from '../../common/js/tinyasr.js';

(function () {
    'use strict';

    const root = document.documentElement;

    let control;
    let focusedField = null;
    let activeField = null;
    let engine = null;
    let mic = null;
    let busy = false;
    let sessionStarted = false;
    let pendingAudio = [];
    const asrState = { committedWords: [], partialWords: [] };
    let hideTimer = 0;

    function getLabels() {
        return {
            start: root.dataset.dictationLabel || 'Dictate',
            startTitle: root.dataset.dictationStartTitle || 'Dictate in Polish on this device',
            stop: root.dataset.dictationStop || 'Stop',
            stopTitle: root.dataset.dictationStopTitle || 'Stop dictation',
            loading: root.dataset.dictationLoading || 'Loading',
            downloading: root.dataset.dictationDownloading || 'Downloading the Polish speech model (about 35 MB on first use)',
            finishing: root.dataset.dictationFinishing || 'Finishing',
            starting: root.dataset.dictationStarting || 'Allow microphone',
            finishingTitle: root.dataset.dictationFinishingTitle || 'Finishing speech recognition',
            inserted: root.dataset.dictationInserted || 'Recognized text inserted.',
            unsupported: root.dataset.dictationUnsupported || 'Dictation requires HTTPS and a browser that supports WebAssembly and AudioWorklet.',
            engineError: root.dataset.dictationEngineError || 'TinyASR could not start in this browser.',
            decompressionError: root.dataset.dictationDecompressionError || 'This browser cannot unpack the speech model.',
            timeout: root.dataset.dictationTimeout || 'Loading TinyASR took too long.'
        };
    }

    let labels = getLabels();

    function isChatField(node) {
        if (!(node instanceof HTMLElement) ||
            !node.matches('.tw-message-input-rich[contenteditable="true"]')) return false;
        if (node.id === 'message-input') return true;
        const embeddedChat = node.closest('.tw-ec-wrapper')?.closest('.tw-embedded-chat');
        return Boolean(embeddedChat && embeddedChat.dataset.canPost !== 'false');
    }

    function createControl() {
        control = document.createElement('button');
        control.type = 'button';
        control.className = 'tw-btn tw-btn-secondary tw-dictation-control';
        control.hidden = true;
        control.setAttribute('aria-label', labels.startTitle);
        control.setAttribute('aria-pressed', 'false');
        control.title = labels.startTitle;
        control.innerHTML = '<i class="fas fa-microphone" aria-hidden="true"></i><span class="tw-sr-only"></span>';
        control.querySelector('span').textContent = labels.start;
        control.addEventListener('pointerdown', event => {
            if (event.pointerType === 'mouse') event.preventDefault();
        });
        control.addEventListener('click', handleControlClick);
        control.addEventListener('focus', () => clearTimeout(hideTimer));
        document.body.appendChild(control);
    }

    function positionControl() {
        if (!control || !focusedField?.isConnected) return;
        const rect = focusedField.getBoundingClientRect();
        const size = control.offsetWidth || 40;
        const inset = 8;
        const left = Math.max(8, Math.min(window.innerWidth - size - 8, rect.right - size - inset));
        const top = Math.max(8, Math.min(window.innerHeight - size - 8, rect.top + inset));
        control.style.setProperty('--tw-dictation-left', `${left}px`);
        control.style.setProperty('--tw-dictation-top', `${top}px`);
    }

    function showControl(field) {
        labels = getLabels();
        if (!control) createControl();
        setControlState(
            busy ? labels.stop : labels.start,
            busy ? labels.stopTitle : labels.startTitle,
            busy
        );
        focusedField = field;
        control.hidden = false;
        positionControl();
    }

    function scheduleHide() {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(() => {
            if (!busy && !control.matches(':focus') && !isChatField(document.activeElement)) {
                control.hidden = true;
                focusedField = null;
            }
        }, 180);
    }

    function setControlState(label, title, pressed) {
        control.querySelector('span').textContent = label;
        control.title = title;
        control.setAttribute('aria-label', title);
        control.setAttribute('aria-pressed', String(pressed));
        control.classList.toggle('tw-dictation-control--active', pressed);
        control.querySelector('i').className = `fas ${pressed ? 'fa-stop' : 'fa-microphone'}`;
        positionControl();
    }

    const ASSET_LABELS = {
        wasm: 'TinyASR WASM',
        model: 'modelu polskiego',
        vad: 'modelu VAD'
    };

    function loadEngine() {
        if (!engine) engine = new tinyasr.TinyAsrEngine(handleWorkerMessage, handleWorkerError);
        return engine.load({
            onProgress: (asset, loaded, total) => {
                const percent = Math.round(loaded / total * 100);
                setControlState(
                    `${percent}%`,
                    `Pobieranie ${ASSET_LABELS[asset] || asset}: ${percent}%`,
                    false
                );
            }
        }).catch(error => {
            if (error.code === 'timeout') throw new Error(labels.timeout);
            if (error.code === 'decompression') throw new Error(labels.decompressionError);
            throw new Error(error.code === 'download' ? error.message : labels.engineError);
        });
    }

    function openMicrophone() {
        const stream = navigator.mediaDevices.getUserMedia({ audio: true });
        return stream.then(async mediaStream => {
            const context = new AudioContext();
            const workletUrl = URL.createObjectURL(new Blob([tinyasr.TINYASR_RESAMPLER_SOURCE], { type: 'text/javascript' }));
            try {
                await context.audioWorklet.addModule(workletUrl);
                const source = context.createMediaStreamSource(mediaStream);
                const processor = new AudioWorkletNode(context, 'wk-tinyasr-resampler');
                const mute = context.createGain();
                mute.gain.value = 0;
                processor.port.onmessage = event => {
                    if (!event.data?.length) return;
                    const chunk = event.data;
                    if (engine?.ready && sessionStarted) {
                        engine.push(chunk);
                    } else if (busy) {
                        pendingAudio.push(chunk);
                    }
                };
                source.connect(processor).connect(mute).connect(context.destination);
                if (context.state === 'suspended') await context.resume();
                return { stream: mediaStream, context, source, processor, mute };
            } catch (error) {
                mediaStream.getTracks().forEach(track => track.stop());
                await context.close();
                throw error;
            } finally {
                URL.revokeObjectURL(workletUrl);
            }
        });
    }

    async function handleControlClick() {
        if (busy) {
            stopDictation();
            return;
        }
        activeField = focusedField;
        if (!isChatField(activeField)) return;
        busy = true;
        control.disabled = false;
        control.setAttribute('aria-busy', 'true');
        setControlState(labels.starting, labels.stopTitle, true);
        asrState.committedWords = [];
        asrState.partialWords = [];
        try {
            if (!tinyasr.tinyAsrSupported() || !navigator.mediaDevices?.getUserMedia) {
                throw new Error(labels.unsupported);
            }
            mic = await openMicrophone();
            if (!busy) {
                closeMicrophone();
                return;
            }
            await loadEngine();
            if (!busy) {
                closeMicrophone();
                return;
            }
            engine.start();
            sessionStarted = true;
            for (const chunk of pendingAudio) {
                engine.push(chunk);
            }
            pendingAudio = [];
            control.disabled = false;
            control.setAttribute('aria-busy', 'false');
            setControlState(labels.stop, labels.stopTitle, true);
        } catch (error) {
            if (busy) fail(error.message || labels.engineError);
        }
    }

    function closeMicrophone() {
        if (!mic) return;
        mic.stream.getTracks().forEach(track => track.stop());
        mic.source.disconnect();
        mic.processor.disconnect();
        mic.mute.disconnect();
        mic.context.close().catch(() => {});
        mic = null;
    }

    function stopDictation() {
        if (!busy) return;
        setControlState(labels.finishing, labels.finishingTitle, true);
        closeMicrophone();
        if (engine?.ready && sessionStarted) engine.stop();
        else finishDictation();
    }

    function insertText(field, text) {
        if (!field || !field.isConnected || !text) return false;
        field.focus({ preventScroll: true });
        if (field.isContentEditable || field.matches('[contenteditable="true"]')) {
            const selection = window.getSelection();
            if (!selection) return;
            if (!selection.rangeCount || !field.contains(selection.anchorNode)) {
                const range = document.createRange();
                range.selectNodeContents(field);
                range.collapse(false);
                selection.removeAllRanges();
                selection.addRange(range);
            }
            const range = selection.getRangeAt(0);
            const configuredMax = Number(field.closest('[data-max-length]')?.dataset.maxLength);
            const chatMax = Number(window.SITE_SETTINGS?.messageMaxLength) ||
                Number(JSON.parse(document.getElementById('chat-message-max-length')?.textContent || '0')) ||
                Number(JSON.parse(document.getElementById('ec-chat-message-max-length')?.textContent || '0')) ||
                500;
            const maxLength = configuredMax || (isChatField(field) ? chatMax : Infinity);
            const selectedLength = selection.toString().length;
            const allowed = Number.isFinite(maxLength)
                ? Math.max(0, maxLength - field.textContent.length + selectedLength)
                : text.length;
            text = text.slice(0, allowed);
            if (!text) return false;
            range.deleteContents();
            const node = document.createTextNode(text);
            range.insertNode(node);
            range.setStartAfter(node);
            range.collapse(true);
            selection.removeAllRanges();
            selection.addRange(range);
        } else {
            const start = Number.isInteger(field.selectionStart) ? field.selectionStart : field.value.length;
            const end = Number.isInteger(field.selectionEnd) ? field.selectionEnd : start;
            const max = Number(field.maxLength);
            const allowed = max > 0 ? Math.max(0, max - field.value.length + end - start) : text.length;
            const inserted = text.slice(0, allowed);
            if (!inserted) return false;
            text = inserted;
            if (typeof field.setRangeText === 'function' && Number.isInteger(field.selectionStart)) {
                field.setRangeText(inserted, start, end, 'end');
            } else {
                field.value = `${field.value.slice(0, start)}${inserted}${field.value.slice(end)}`;
            }
        }
        field.dispatchEvent(new InputEvent('input', {
            bubbles: true,
            inputType: 'insertText',
            data: text
        }));
        return true;
    }

    function finishDictation() {
        const text = tinyasr.wordsText([...asrState.committedWords, ...asrState.partialWords]).trim();
        const inserted = text && insertText(activeField, text);
        activeField = null;
        asrState.committedWords = [];
        asrState.partialWords = [];
        busy = false;
        sessionStarted = false;
        pendingAudio = [];
        control.disabled = false;
        control.setAttribute('aria-busy', 'false');
        setControlState(labels.start, labels.startTitle, false);
        if (inserted) window.showToast?.(labels.inserted);
        scheduleHide();
    }

    function fail(message) {
        closeMicrophone();
        busy = false;
        sessionStarted = false;
        pendingAudio = [];
        control.disabled = false;
        control.setAttribute('aria-busy', 'false');
        setControlState(labels.start, labels.startTitle, false);
        window.showToast?.(message);
        scheduleHide();
    }

    function handleWorkerMessage(data) {
        if (data.type === 'listening') {
            control.setAttribute('aria-busy', 'false');
        } else if (data.type === 'events') {
            tinyasr.applyEvents(data.events, asrState);
        } else if (data.type === 'finished') {
            sessionStarted = false;
            tinyasr.applyEvents(data.events, asrState);
            finishDictation();
        } else if (data.type === 'error') {
            fail(data.message);
        }
    }

    function handleWorkerError() {
        if (busy) fail(labels.engineError);
    }

    document.addEventListener('focusin', event => {
        const field = event.target.closest?.('.tw-message-input-rich[contenteditable="true"]');
        if (isChatField(field)) showControl(field);
    });
    document.addEventListener('focusout', scheduleHide);
    window.addEventListener('resize', positionControl);
    window.addEventListener('scroll', positionControl, true);
    document.addEventListener('wk:page-content-loaded', () => {
        if (busy && (!activeField?.isConnected || !isChatField(activeField))) stopDictation();
        if (isChatField(document.activeElement)) showControl(document.activeElement);
        else scheduleHide();
    });
    document.addEventListener('visibilitychange', () => {
        if (document.hidden && busy) stopDictation();
    });

    window.WikikracjaDictation = { isChatField, wordsText: tinyasr.wordsText, applyEvents: tinyasr.applyEvents, insertText };
})();
