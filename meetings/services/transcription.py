import logging
from datetime import datetime as dt_datetime

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.utils import timezone

from core.presence import PRESENCE_GROUP
from core.utils import user_display_name

log = logging.getLogger(__name__)

STATE_CACHE_KEY = 'meeting_transcription:state'
LAST_SPEECH_CACHE_KEY = 'meeting_transcription:last_speech'
STATE_CACHE_TTL = 60 * 60 * 24 * 30
SILENCE_AUTO_DISABLE_SECONDS = 600
# Speech is recognized on-device (TinyASR); the server only receives finished
# text. 30 s of dense speech is far below this limit.
MAX_TEXT_CHARS = 4000


def get_state():
    state = cache.get(STATE_CACHE_KEY) or {}
    return {'active': bool(state.get('active')), 'enabled_by': state.get('enabled_by'), 'enabled_at': state.get('enabled_at')}


def set_active(active, user, auto=False):
    previous = cache.get(STATE_CACHE_KEY) or {}
    state = {
        'active': bool(active),
        'enabled_by': user.pk if active else None,
        # Keep enabled_at across the OFF transition so trailing utterances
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


def auto_disable_if_silent(user):
    """Apply the existing inactivity policy when a client polls state."""
    if not silence_exceeded():
        return False
    set_active(False, user, auto=True)
    return True


GRACE_SECONDS_AFTER_DISABLE = 120


def accepts_entries():
    """True when transcribed text should be accepted.

    Besides the active state, accept text for a short grace period after
    transcription was turned off — clients finish their trailing utterance
    exactly at that moment and it was spoken while transcription was on.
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


def append_transcript_text(user, text, when=None):
    """Append one locally-recognized utterance to the daily board document.

    The audio is not uploaded to the transcription endpoint or stored here;
    only finished text is stored, attributed to the floor holder. The ordinary
    LiveKit meeting audio transport remains unchanged.
    """
    from meetings.services.documents import append_transcription_entry

    note_speech()
    append_transcription_entry(speaker_name=user_display_name(user), text=text, when=when or timezone.now(), actor=user)
