"""Current meeting topic: an ephemeral, cache-held pointer to the activity
being discussed in the shared group conversation.

The state is operational, not an audited business record — the durable trace of
topic changes is the chapter written into the daily transcription document.
Any participant of the voice conversation may switch the topic; mutation is
serialized with a short cache lock and every write carries a monotonically
increasing version so clients can discard stale broadcasts (last write wins).
"""

import logging
import time

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string

from core.presence import PRESENCE_GROUP
from core.utils import user_display_name

log = logging.getLogger(__name__)

TOPIC_CACHE_KEY = 'meeting_topic:state'
TOPIC_CACHE_TTL_SECONDS = 60 * 60 * 24 * 30


def _task_in_realization(task_id):
    from tasks.models import Task

    return Task.objects.in_realization().filter(pk=task_id).first()


def get_state():
    """Return the raw cache state dict, or {} when no topic is set."""
    state = cache.get(TOPIC_CACHE_KEY)
    return state if isinstance(state, dict) else {}


def _payload(state):
    task_id = state.get('task_id')
    if not task_id:
        return None
    from tasks.models import Task

    task = Task.objects.filter(pk=task_id).first()
    if task is None:
        return None
    set_by = None
    if state.get('set_by_id'):
        from django.contrib.auth import get_user_model

        set_by_user = get_user_model().objects.filter(pk=state['set_by_id']).first()
        set_by = user_display_name(set_by_user) if set_by_user else ''
    return {
        'task_id': task.pk,
        'title': task.title,
        'url': reverse('tasks:detail', kwargs={'pk': task.pk}),
        'set_by_display_name': set_by or '',
        'set_at': state.get('set_at'),
        'version': int(state.get('version') or 0),
    }


def current_topic():
    """Return the validated public topic payload, clearing stale state.

    Validation is lazy: when the pointed activity leaves the realization phase
    (or is closed), the topic is dropped on the first read instead of requiring
    a write hook in the tasks module.
    """
    state = get_state()
    if not state.get('task_id'):
        return None
    if _task_in_realization(state['task_id']) is None:
        log.info('Meeting topic %s dropped: activity is no longer in realization', state['task_id'])
        stale_task_id = state['task_id']

        def clear_stale(previous):
            if previous.get('task_id') != stale_task_id:
                return previous, False
            return {'version': int(previous.get('version') or 0) + 1}, True

        state, changed = _update_state(clear_stale)
        if changed:
            broadcast_state()
        if state.get('task_id'):
            return _payload(state)
        return None
    return _payload(state)


def user_can_change_topic(user):
    """Only participants of the ongoing voice conversation may switch the topic.

    Participation means an unexpired ready session (speaker joined), independent
    of the microphone state — matching the contract documented in the plan.
    """
    if not user or not user.is_authenticated:
        return False
    from obywatele.services import citizens_audio_room_name, citizens_audio_user_is_ready

    return citizens_audio_user_is_ready(citizens_audio_room_name(), user.pk)


def initial_state():
    """Websocket initial-state fragment registered in core.realtime_state_registry."""
    topic = current_topic()
    return {'topic': topic, 'version': current_version()}


def _write_state(state):
    cache.set(TOPIC_CACHE_KEY, state, TOPIC_CACHE_TTL_SECONDS)


def _update_state(update):
    lock_key = f'{TOPIC_CACHE_KEY}:lock'
    lock_token = get_random_string(32)
    deadline = time.monotonic() + 1
    while not cache.add(lock_key, lock_token, timeout=5):
        if time.monotonic() >= deadline:
            raise TimeoutError('Meeting topic state is busy.')
        time.sleep(0.01)
    try:
        state, changed = update(get_state())
        if changed:
            _write_state(state)
        return state, changed
    finally:
        try:
            if cache.get(lock_key) == lock_token:
                cache.delete(lock_key)
        except Exception:
            pass


def current_version():
    return int(get_state().get('version') or 0)


def set_topic(task_id, user):
    """Switch the discussed activity. Last write wins; concurrent writes are
    serialized with a short cache lock so the version strictly increases.

    Raises ValueError when the activity is not in realization anymore.
    """
    from tasks.models import Task

    task = Task.objects.in_realization().filter(pk=task_id).first()
    if task is None:
        raise ValueError('Activity is not in realization.')

    def build_state(previous):
        return ({'task_id': task.pk, 'set_by_id': user.pk, 'set_at': timezone.now().isoformat(), 'version': int(previous.get('version') or 0) + 1}, True)

    state, _changed = _update_state(build_state)

    payload = _payload(state)
    log.info('Meeting topic set to activity %s by user %s (version %s)', task.pk, user.pk, state['version'])
    broadcast_state()
    maybe_write_chapter(task.pk, task.title, actor=user)
    return payload


def clear_topic(user):
    """Clear the current topic and advance its version for last-write-wins clients."""

    def build_state(previous):
        if not previous.get('task_id'):
            return previous, False
        return {'version': int(previous.get('version') or 0) + 1}, True

    _state, changed = _update_state(build_state)
    if changed:
        log.info('Meeting topic cleared by user %s (version %s)', user.pk, current_version())
        broadcast_state()
    return current_version()


def maybe_write_chapter(task_id, task_title, actor=None):
    """Write a transcription chapter for the given topic when transcription is active.

    Chapter writing is best-effort: a document failure must never block switching
    the discussed activity.
    """
    from meetings.services import transcription as transcription_service
    from meetings.services.documents import append_transcription_topic_chapter

    if not transcription_service.get_state().get('active'):
        return
    try:
        append_transcription_topic_chapter(task_id=task_id, task_title=task_title, actor=actor)
    except Exception:
        log.exception('Could not write the transcription topic chapter for activity %s', task_id)


def broadcast_state():
    try:
        channel_layer = get_channel_layer()
        if channel_layer is None:
            return
        topic = current_topic()
        async_to_sync(channel_layer.group_send)(PRESENCE_GROUP, {'type': 'meeting_topic.state', 'topic': topic, 'version': current_version()})
    except Exception:
        log.exception('Meeting topic state broadcast failed')
