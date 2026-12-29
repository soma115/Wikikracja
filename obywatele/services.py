import re
import time

from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.db import transaction
from django.utils.crypto import get_random_string
from django.utils.translation import gettext as _

from chat.models import Room
from chat.services import ensure_system_rooms, send_message

AUDIO_READY_SESSION_TTL_SECONDS = 120
AUDIO_READY_HANDOFF_TTL_SECONDS = 10
AUDIO_CONNECTION_QUALITY_VALUES = frozenset({'excellent', 'good', 'poor', 'lost'})
CITIZENS_AUDIO_ROOM_PREFIX = 'citizens-audio-'
_AUDIO_CONNECTION_QUALITY_SEVERITY = {'excellent': 1, 'good': 2, 'poor': 3, 'lost': 4}

# Server-side media ownership lease per (room, user): the cache key
# f'{room_name}:audio-ownership:{user_id}' holds the owning session_id.
# The TTL must comfortably exceed the 30 s client heartbeat, including the
# ~60 s timer throttling of backgrounded tabs, so the owner does not lose the
# lease while alive; expiry is what transfers ownership after the owner dies.
AUDIO_OWNERSHIP_TTL_SECONDS = 90

# The active speaker keeps the floor for this long after the last detected
# voice heartbeat. The client sends one final heartbeat when local silence
# starts, so this is the user-visible post-speech grace period.
AUDIO_FLOOR_GRACE_SECONDS = 1.0
AUDIO_FLOOR_STATE_TTL_SECONDS = 60


def citizens_audio_instance_number():
    instance_number = str(getattr(settings, 'LIVEKIT_INSTANCE_NUMBER', '')).strip()
    return instance_number if re.fullmatch(r'\d{1,10}', instance_number) else ''


def citizens_audio_room_name():
    instance_number = citizens_audio_instance_number()
    if not instance_number:
        return ''
    return f'{CITIZENS_AUDIO_ROOM_PREFIX}{instance_number}'


def citizens_audio_room_state_group_name():
    instance_number = citizens_audio_instance_number()
    if not instance_number:
        return 'citizens_audio_state_disabled'
    return f'citizens_audio_state_{instance_number}'


def _audio_ready_state(sessions, now):
    active = {}
    for session_id, session in sessions.items():
        if not isinstance(session, dict):
            continue
        try:
            expires_at = float(session.get('expires_at', 0))
        except (TypeError, ValueError):
            continue
        if expires_at > now:
            active[session_id] = session
    users = {}
    qualities = {}
    for session in active.values():
        key = session.get('presence_key')
        if not isinstance(key, str):
            continue
        users[key] = users.get(key, False) or session.get('microphone_enabled') is True
        quality = session.get('connection_quality')
        if _AUDIO_CONNECTION_QUALITY_SEVERITY.get(quality, 0) > _AUDIO_CONNECTION_QUALITY_SEVERITY.get(qualities.get(key), 0):
            qualities[key] = quality
    presence_keys = sorted(users)
    # Listening readiness controls room quorum; microphone state is independent.
    room_active = len(users) >= 2
    return {'presence_keys': presence_keys, 'microphone_states': users, 'qualities': qualities, 'ready_account_count': len(users), 'room_active': room_active}


def _mutate_citizens_audio_sessions(room_name, mutate):
    cache_key = f'{room_name}:ready-sessions'
    aggregate_key = f'{cache_key}:aggregate'
    lock_key = f'{cache_key}:lock'
    lock_token = get_random_string(32)
    deadline = time.monotonic() + 1
    while not cache.add(lock_key, lock_token, timeout=5):
        if time.monotonic() >= deadline:
            raise TimeoutError('Citizens audio session state is busy.')
        time.sleep(0.01)
    try:
        now = time.time()
        sessions = cache.get(cache_key, {})
        sessions = sessions if isinstance(sessions, dict) else {}
        sessions = {session_id: session for session_id, session in sessions.items() if isinstance(session, dict) and session.get('expires_at', 0) > now}
        previous_state = cache.get(aggregate_key)
        if not isinstance(previous_state, dict):
            previous_state = _audio_ready_state(sessions, now)
        mutate(sessions, now)
        cache.set(cache_key, sessions, timeout=AUDIO_READY_SESSION_TTL_SECONDS + 15)
        state = _audio_ready_state(sessions, now)
        cache.set(aggregate_key, state, timeout=AUDIO_READY_SESSION_TTL_SECONDS + 15)
        return {**state, 'state_changed': state != previous_state}
    finally:
        try:
            if cache.get(lock_key) == lock_token:
                cache.delete(lock_key)
        except Exception:
            pass


def update_citizens_audio_session(room_name, session_id, user_id, presence_key, ready, microphone_enabled, handoff=False, connection_quality=None):
    def mutate(sessions, now):
        existing = sessions.get(session_id)
        if existing and existing.get('user_id') != user_id:
            raise ValueError('Citizens audio session belongs to another user.')
        if not ready:
            sessions.pop(session_id, None)
            return
        ttl = AUDIO_READY_HANDOFF_TTL_SECONDS if handoff else AUDIO_READY_SESSION_TTL_SECONDS
        sessions[session_id] = {
            'user_id': user_id,
            'presence_key': presence_key,
            'microphone_enabled': microphone_enabled,
            'connection_quality': connection_quality if connection_quality in AUDIO_CONNECTION_QUALITY_VALUES else None,
            'expires_at': now + ttl,
        }

    return _mutate_citizens_audio_sessions(room_name, mutate)


def peek_citizens_audio_state(room_name):
    """Read the current readiness state without consuming aggregate change detection."""
    now = time.time()
    sessions = cache.get(f'{room_name}:ready-sessions', {})
    return _audio_ready_state(sessions if isinstance(sessions, dict) else {}, now)


def get_citizens_audio_state(room_name):
    state = peek_citizens_audio_state(room_name)
    cache_key = f'{room_name}:ready-sessions'
    aggregate_key = f'{cache_key}:aggregate'
    previous_state = cache.get(aggregate_key)
    if isinstance(previous_state, dict) and state != previous_state:
        cache.set(aggregate_key, state, timeout=AUDIO_READY_SESSION_TTL_SECONDS + 15)
        state['state_changed'] = True
    return state


def citizens_audio_session_can_connect(room_name, session_id, user_id):
    now = time.time()
    sessions = cache.get(f'{room_name}:ready-sessions', {})
    if not isinstance(sessions, dict):
        return False
    session = sessions.get(session_id)
    if not isinstance(session, dict) or session.get('user_id') != user_id:
        return False
    try:
        if float(session.get('expires_at', 0)) <= now:
            return False
    except (TypeError, ValueError):
        return False
    return _audio_ready_state(sessions, now)['room_active']


def citizens_audio_user_is_ready(room_name, user_id):
    """Return whether the user has at least one unexpired ready session in the voice room.

    Readiness means the participant joined the group conversation (speaker on),
    regardless of microphone state — this is the participation contract used by
    the meetings module for meeting-wide actions.
    """
    if not room_name or not user_id:
        return False
    now = time.time()
    sessions = cache.get(f'{room_name}:ready-sessions', {})
    if not isinstance(sessions, dict):
        return False
    for session in sessions.values():
        if not isinstance(session, dict) or session.get('user_id') != user_id:
            continue
        try:
            if float(session.get('expires_at', 0)) > now:
                return True
        except (TypeError, ValueError):
            continue
    return False


def citizens_audio_participants(room_name):
    """Return unexpired ready sessions merged per user for the voice room.

    Each entry carries the pseudonymized presence key (a deterministic hash of
    the user id, shared by all sessions of that user) and a microphone flag that
    is true when any of the user's sessions publishes an unmuted microphone.
    Raw session internals stay in the audio module — consumers such as the
    meetings module receive only this projection.
    """
    if not room_name:
        return []
    now = time.time()
    sessions = cache.get(f'{room_name}:ready-sessions', {})
    if not isinstance(sessions, dict):
        return []
    by_user = {}
    for session in sessions.values():
        if not isinstance(session, dict):
            continue
        user_id = session.get('user_id')
        presence_key = session.get('presence_key')
        if not user_id or not isinstance(presence_key, str):
            continue
        try:
            if float(session.get('expires_at', 0)) <= now:
                continue
        except (TypeError, ValueError):
            continue
        entry = by_user.setdefault(user_id, {'user_id': user_id, 'presence_key': presence_key, 'microphone_enabled': False})
        if session.get('microphone_enabled'):
            entry['microphone_enabled'] = True
    return list(by_user.values())


def remove_citizens_audio_user_sessions(room_name, user_id):
    def mutate(sessions, _now):
        for session_id, session in list(sessions.items()):
            if isinstance(session, dict) and session.get('user_id') == user_id:
                sessions.pop(session_id, None)

    return _mutate_citizens_audio_sessions(room_name, mutate)


def _audio_floor_key(room_name):
    return f'{room_name}:floor'


def _public_audio_floor_state(state, now):
    state = state if isinstance(state, dict) else {}
    speaker_key = state.get('presence_key') if isinstance(state.get('presence_key'), str) else ''
    try:
        expires_at = float(state.get('expires_at', 0))
    except (TypeError, ValueError):
        expires_at = 0
    try:
        updated_at = float(state.get('updated_at', 0))
    except (TypeError, ValueError):
        updated_at = 0
    active = bool(speaker_key) and expires_at > now
    return {'speaker_key': speaker_key if active else '', 'expires_in_ms': max(0, round((expires_at - now) * 1000)) if active else 0, 'updated_at': round(updated_at * 1000)}


def get_citizens_audio_floor_state(room_name):
    if not room_name:
        return _public_audio_floor_state({}, time.time())
    return _public_audio_floor_state(cache.get(_audio_floor_key(room_name)), time.time())


def update_citizens_audio_floor(room_name, session_id, user_id, presence_key, speaking):
    """Claim, renew or release the single-speaker floor.

    Claims are heartbeats driven by client-side local voice detection. A claim
    is valid until AUDIO_FLOOR_GRACE_SECONDS after the most recent heartbeat;
    no scheduler is needed because the next claimant can atomically take over
    after expiry. `updated_at` is part of the public payload so clients can
    ignore stale websocket/REST messages arriving out of order.
    """
    if not room_name or not citizens_audio_session_can_connect(room_name, session_id, user_id):
        raise ValueError('Citizens audio session cannot control the floor.')

    cache_key = _audio_floor_key(room_name)
    lock_key = f'{cache_key}:lock'
    lock_token = get_random_string(32)
    deadline = time.monotonic() + 1
    while not cache.add(lock_key, lock_token, timeout=5):
        if time.monotonic() >= deadline:
            raise TimeoutError('Citizens audio floor state is busy.')
        time.sleep(0.01)
    try:
        now = time.time()
        state = cache.get(cache_key)
        state = state if isinstance(state, dict) else {}
        current_key = state.get('presence_key') if isinstance(state.get('presence_key'), str) else ''
        try:
            current_expires_at = float(state.get('expires_at', 0))
        except (TypeError, ValueError):
            current_expires_at = 0
        current_is_active = bool(current_key) and current_expires_at > now

        granted = False
        if speaking:
            if current_is_active and current_key != presence_key:
                return {**_public_audio_floor_state(state, now), 'granted': False}
            state = {'presence_key': presence_key, 'user_id': user_id, 'expires_at': now + AUDIO_FLOOR_GRACE_SECONDS, 'updated_at': now}
            cache.set(cache_key, state, timeout=AUDIO_FLOOR_STATE_TTL_SECONDS)
            # Companion record of recent ownership: the public floor state is
            # cleared on release, but transcription finalization trails the
            # last heartbeat, so receivers need a short ownership memory.
            cache.set(f'{cache_key}:last-owner', {'user_id': user_id, 'held_until': state['expires_at']}, timeout=AUDIO_FLOOR_STATE_TTL_SECONDS)
            granted = True
        elif current_key == presence_key:
            state = {'presence_key': '', 'user_id': None, 'expires_at': 0, 'updated_at': now}
            cache.set(cache_key, state, timeout=AUDIO_FLOOR_STATE_TTL_SECONDS)

        return {**_public_audio_floor_state(state, now), 'granted': granted}
    finally:
        try:
            if cache.get(lock_key) == lock_token:
                cache.delete(lock_key)
        except Exception:
            pass


def citizens_audio_user_holds_floor(room_name, user_id, grace_seconds=0):
    """True when the user holds the floor now, or held it within grace_seconds.

    Recognition finalization trails the last floor heartbeat (audio keeps
    flowing for a moment after the speaker falls silent), so callers that
    validate trailing results pass a grace window; the default is strict
    active ownership.
    """
    if not room_name:
        return False
    now = time.time()
    state = cache.get(_audio_floor_key(room_name))
    if isinstance(state, dict):
        try:
            expires_at = float(state.get('expires_at', 0))
        except (TypeError, ValueError):
            expires_at = 0
        if state.get('user_id') == user_id and state.get('presence_key') and expires_at > now:
            return True
        if state.get('presence_key') and expires_at > now:
            return False
    if grace_seconds <= 0:
        return False
    last = cache.get(f'{_audio_floor_key(room_name)}:last-owner')
    if not isinstance(last, dict):
        return False
    try:
        held_until = float(last.get('held_until', 0))
    except (TypeError, ValueError):
        return False
    return last.get('user_id') == user_id and held_until + grace_seconds > now


def _audio_ownership_key(room_name, user_id):
    return f'{room_name}:audio-ownership:{user_id}'


def _claim_audio_ownership(room_name, user_id, session_id):
    """Claim or renew the media ownership lease for this session.

    The first live session wins; other sessions of the same user stay passive
    until the owner stops heartbeating and the lease expires. Returns True when
    this session is the owner. cache.add is the atomic claim primitive, so two
    concurrent sessions cannot both become owner, and cache.touch renews the
    lease without overwriting a concurrent claim.
    """
    ownership_key = _audio_ownership_key(room_name, user_id)
    if cache.add(ownership_key, session_id, timeout=AUDIO_OWNERSHIP_TTL_SECONDS):
        return True
    if cache.get(ownership_key) == session_id:
        cache.touch(ownership_key, timeout=AUDIO_OWNERSHIP_TTL_SECONDS)
        return True
    return False


def _release_audio_ownership(room_name, user_id):
    """Release the media ownership lease for a user."""
    cache.delete(_audio_ownership_key(room_name, user_id))


def _release_audio_ownership_if_owner(room_name, user_id, session_id):
    """Release the media ownership lease only when this session holds it.

    Used for the final handoff heartbeat: the page is unloading, so the
    session will never heartbeat again, and keeping its lease would force the
    restored successor session into a passive role for the rest of the lease
    TTL. A passive session's handoff must not release another session's
    lease, hence the ownership check. A fresh claim can only appear after the
    key is gone, so the get/delete pair cannot delete someone else's claim.
    """
    ownership_key = _audio_ownership_key(room_name, user_id)
    if cache.get(ownership_key) == session_id:
        cache.delete(ownership_key)


def invalidate_user_sessions(user):
    session_ids = [session.pk for session in Session.objects.all().iterator() if session.get_decoded().get(SESSION_KEY) == str(user.pk)]
    if session_ids:
        Session.objects.filter(pk__in=session_ids).delete()


def release_blocked_user_resources(user):
    """Release resources that cannot remain owned by a blocked user."""
    from bookkeeping.models import Transaction
    from tasks.models import Task, TaskVote

    with transaction.atomic():
        Task.objects.filter(assigned_to=user).update(assigned_to=None)
        Task.approved_helpers.through.objects.filter(user_id=user.pk).delete()
        TaskVote.objects.filter(user=user).delete()

        Transaction.objects.filter(author=user).update(author=None)


def publish_deletion_feedback(reason, *, anonymous, author_name=''):
    """Publish an account-deletion opinion in the shared Inbox."""
    inbox = Room.objects.filter(system_key='inbox', public=True).first()
    if inbox is None:
        inbox = ensure_system_rooms().get('inbox')
    if inbox is None or not inbox.public:
        raise RuntimeError('The Inbox room is unavailable.')

    author_label = _('Former group member') if anonymous else author_name
    message_text = _('Account-deletion feedback from a former group member. This message was published because its author chose to share it.\n\n%(reason)s') % {'reason': reason}
    async_to_sync(send_message)(inbox, message_text, sender=None, anonymous=anonymous, sender_display_name=author_label, linkify=True)
