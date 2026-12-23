import logging
import re
from datetime import datetime as dt_datetime
from pathlib import Path

import httpx
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from core.presence import PRESENCE_GROUP
from core.utils import user_display_name

log = logging.getLogger(__name__)

STATE_CACHE_KEY = 'meeting_transcription:state'
LAST_SPEECH_CACHE_KEY = 'meeting_transcription:last_speech'
STATE_CACHE_TTL = 60 * 60 * 24 * 30
SEGMENT_DIR_NAME = 'transkrypcje'
MAX_SEGMENT_BYTES = 8 * 1024 * 1024
ASR_TIMEOUT_SECONDS = 120
SILENCE_AUTO_DISABLE_SECONDS = 600


def asr_http_configured():
    return bool(getattr(settings, 'ASR_NIM_URL', ''))


def asr_grpc_configured():
    return bool(getattr(settings, 'ASR_NIM_GRPC_TARGET', ''))


def asr_configured():
    return asr_http_configured() or asr_grpc_configured() or bool(getattr(settings, 'ELEVENLABS_API_KEY', ''))


def get_state():
    state = cache.get(STATE_CACHE_KEY) or {}
    return {'active': bool(state.get('active')), 'enabled_by': state.get('enabled_by'), 'enabled_at': state.get('enabled_at'), 'asr_configured': asr_configured()}


def set_active(active, user, auto=False):
    if active and not asr_configured():
        return get_state()
    previous = cache.get(STATE_CACHE_KEY) or {}
    state = {
        'active': bool(active),
        'enabled_by': user.pk if active else None,
        # Keep enabled_at across the OFF transition so trailing segments
        # recorded while transcription was on can still be validated.
        'enabled_at': previous.get('enabled_at') if not active else timezone.now().isoformat(),
        'disabled_at': None if active else timezone.now().isoformat(),
    }
    cache.set(STATE_CACHE_KEY, state, STATE_CACHE_TTL)
    if active:
        # Fresh baseline: silence is measured from activation until the first
        # recognized speech.
        cache.delete(LAST_SPEECH_CACHE_KEY)
    if auto:
        log.info('Meeting transcription auto-disabled after %ss of silence', SILENCE_AUTO_DISABLE_SECONDS)
    else:
        log.info('Meeting transcription toggled by user %s -> %s', user.pk, 'on' if active else 'off')
    broadcast_state()
    if active:
        # Activation starts a chapter for the topic already under discussion;
        # topic changes while transcription is off never create empty chapters.
        from meetings.services import topic as topic_service

        topic = topic_service.current_topic()
        if topic:
            topic_service.maybe_write_chapter(topic['task_id'], topic['title'], actor=user)
    return get_state()


def note_speech():
    cache.set(LAST_SPEECH_CACHE_KEY, timezone.now().isoformat(), STATE_CACHE_TTL)


def silence_exceeded():
    """True when transcription is on but nobody produced recognized speech for
    SILENCE_AUTO_DISABLE_SECONDS. Speech timestamps are global across all
    participants — one speaker keeps the transcription alive for everyone.
    The baseline before the first recognized speech is the activation time."""
    state = cache.get(STATE_CACHE_KEY) or {}
    if not state.get('active'):
        return False
    reference = cache.get(LAST_SPEECH_CACHE_KEY) or state.get('enabled_at')
    if not reference:
        return False
    try:
        when = dt_datetime.fromisoformat(reference)
    except (TypeError, ValueError):
        return False
    return (timezone.now() - when).total_seconds() > SILENCE_AUTO_DISABLE_SECONDS


GRACE_SECONDS_AFTER_DISABLE = 120


def accepts_segments():
    """True when segment uploads should be processed.

    Besides the active state, accept segments for a short grace period after
    transcription was turned off — clients flush their trailing audio exactly
    at that moment and it was recorded while transcription was on.
    """
    state = cache.get(STATE_CACHE_KEY) or {}
    if state.get('active'):
        return True
    disabled_at = state.get('disabled_at')
    if not disabled_at:
        return False
    try:
        when = dt_datetime.fromisoformat(disabled_at)
    except (TypeError, ValueError):
        return False
    return (timezone.now() - when).total_seconds() <= GRACE_SECONDS_AFTER_DISABLE


def broadcast_state():
    try:
        channel_layer = get_channel_layer()
        if channel_layer is None:
            return
        async_to_sync(channel_layer.group_send)(PRESENCE_GROUP, {'type': 'transcription.state', **get_state()})
    except Exception:
        log.exception('Meeting transcription state broadcast failed')


def _safe_session_id(session_id):
    return re.sub(r'[^a-zA-Z0-9_-]', '', session_id or '')[:64] or 'session'


def segment_path(user, session_id, seq):
    day = timezone.localdate()
    return Path(settings.MEDIA_ROOT) / SEGMENT_DIR_NAME / day.isoformat() / str(user.pk) / f'{_safe_session_id(session_id)}-{int(seq):04d}.wav'


def save_segment(user, session_id, seq, body):
    path = segment_path(user, session_id, seq)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return path


def _transcribe_http(path):
    url = f"{settings.ASR_NIM_URL}/v1/audio/transcriptions"
    headers = {}
    api_key = getattr(settings, 'ASR_NIM_API_KEY', '')
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'
    with open(path, 'rb') as audio:
        response = httpx.post(
            url, files={'file': (path.name, audio, 'audio/wav')}, data={'language': getattr(settings, 'ASR_LANGUAGE', 'multi'), 'response_format': 'json'}, headers=headers, timeout=ASR_TIMEOUT_SECONDS
        )
    response.raise_for_status()
    return (response.json().get('text') or '').strip()


def _wav_pcm_bytes(path):
    """Extract raw PCM from a WAV file for the gRPC endpoint.

    Riva expects raw PCM bytes, not a WAV container; clients upload WAV
    16 kHz mono 16-bit which matches the RecognitionConfig below.
    """
    import wave

    with wave.open(str(path), 'rb') as wav:
        if wav.getframerate() != 16000 or wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise ValueError('Unsupported WAV format: expected 16 kHz 16-bit mono')
        return wav.readframes(wav.getnframes())


def _transcribe_grpc(path):
    """Offline recognition through the hosted NVIDIA NIM gRPC endpoint.

    Used for the build.nvidia.com hosted API (e.g. Parakeet RNNT), which is
    gRPC-only; self-hosted NIMs prefer the plain HTTP path above.
    """
    import grpc
    from riva.client.proto import riva_asr_pb2 as rasr
    from riva.client.proto import riva_asr_pb2_grpc as rasr_grpc
    from riva.client.proto import riva_audio_pb2 as raud

    metadata = []
    function_id = getattr(settings, 'ASR_NIM_FUNCTION_ID', '')
    if function_id:
        metadata.append(('function-id', function_id))
    api_key = getattr(settings, 'ASR_NIM_API_KEY', '')
    if api_key:
        metadata.append(('authorization', f'Bearer {api_key}'))

    channel = grpc.secure_channel(settings.ASR_NIM_GRPC_TARGET, grpc.ssl_channel_credentials())
    try:
        stub = rasr_grpc.RivaSpeechRecognitionStub(channel)
        config = rasr.RecognitionConfig(
            encoding=raud.LINEAR_PCM, sample_rate_hertz=16000, audio_channel_count=1, language_code=getattr(settings, 'ASR_LANGUAGE', 'multi'), max_alternatives=1, enable_automatic_punctuation=True
        )
        # The hosted NIM only produces transcripts via StreamingRecognize —
        # unary Recognize accepts the request but returns results without
        # alternatives, and without max_alternatives=1 streaming results also
        # come back with an empty alternatives list. Send the config first,
        # then ~200 ms PCM chunks.
        streaming_config = rasr.StreamingRecognitionConfig(config=config, interim_results=False)

        def requests():
            yield rasr.StreamingRecognizeRequest(streaming_config=streaming_config)
            pcm = _wav_pcm_bytes(path)
            chunk = 16000 * 2 * 200 // 1000  # 200 ms of 16 kHz 16-bit mono
            for i in range(0, len(pcm), chunk):
                yield rasr.StreamingRecognizeRequest(audio_content=pcm[i : i + chunk])

        transcripts = []
        for response in stub.StreamingRecognize(requests(), metadata=metadata, timeout=ASR_TIMEOUT_SECONDS):
            for result in response.results:
                for alternative in result.alternatives:
                    transcript = (alternative.transcript or '').strip()
                    if transcript:
                        transcripts.append(transcript)
        return ' '.join(transcripts).strip()
    finally:
        channel.close()


def _language_hint():
    """ISO 639-1 hint for APIs that accept one ('pl-PL' -> 'pl'); '' for auto."""
    language = getattr(settings, 'ASR_LANGUAGE', 'multi')
    if not language or language == 'multi':
        return ''
    return language.split('-')[0].lower()


def _transcribe_elevenlabs(path):
    """Hosted ElevenLabs Scribe REST API — supports a language hint, which the
    auto-detect-only NVIDIA endpoint lacks."""
    data = {'model_id': getattr(settings, 'ELEVENLABS_STT_MODEL', 'scribe_v1')}
    hint = _language_hint()
    if hint:
        data['language_code'] = hint
    with open(path, 'rb') as audio:
        response = httpx.post(
            'https://api.elevenlabs.io/v1/speech-to-text', files={'file': (path.name, audio, 'audio/wav')}, data=data, headers={'xi-api-key': settings.ELEVENLABS_API_KEY}, timeout=ASR_TIMEOUT_SECONDS
        )
    response.raise_for_status()
    return (response.json().get('text') or '').strip()


def transcribe_audio_file(path):
    if asr_http_configured():
        return _transcribe_http(path)
    if getattr(settings, 'ELEVENLABS_API_KEY', ''):
        return _transcribe_elevenlabs(path)
    return _transcribe_grpc(path)


def process_segment(user, path, recorded_at=None):
    """Transcribe a saved segment and append the text to the daily board document.

    The audio file is deleted after a successful transcription. On ASR failure the
    exception propagates and the file is kept for manual inspection.
    """
    from meetings.services.documents import append_transcription_entry

    text = transcribe_audio_file(path)
    if text:
        note_speech()
        append_transcription_entry(speaker_name=user_display_name(user), text=text, when=recorded_at or timezone.now(), actor=user)
    if not getattr(settings, 'ASR_KEEP_SEGMENTS', False):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning('Could not delete transcription segment %s', path)
    return text
