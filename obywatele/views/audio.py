import json
import re
from urllib.parse import urlsplit

import httpx
import jwt
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings as s
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.utils.crypto import get_random_string, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.utils import user_display_name
from obywatele.models import Uzytkownik
from obywatele.services import (
    AUDIO_CONNECTION_QUALITY_VALUES,
    CITIZENS_AUDIO_ROOM_PREFIX,
    _claim_audio_ownership,
    _release_audio_ownership,
    _release_audio_ownership_if_owner,
    citizens_audio_room_name,
    citizens_audio_room_state_group_name,
    citizens_audio_session_can_connect,
    get_citizens_audio_floor_state,
    get_citizens_audio_state,
    remove_citizens_audio_user_sessions,
    update_citizens_audio_floor,
    update_citizens_audio_session,
)

from .common import log

CITIZENS_AUDIO_IDENTITY_PATTERN = re.compile(rf'^{re.escape(CITIZENS_AUDIO_ROOM_PREFIX)}([a-f0-9]{{32}})-[A-Za-z0-9]+$')


def citizens_audio_presence_key(user_id):
    return salted_hmac('citizens-audio-presence', str(user_id)).hexdigest()[:32]


def _get_livekit_config():
    if not citizens_audio_room_name():
        return None
    livekit_url = s.LIVEKIT_URL
    try:
        parsed_url = urlsplit(livekit_url)
        valid_url = parsed_url.hostname and (parsed_url.scheme == 'wss' or (s.DEBUG and parsed_url.scheme == 'ws'))
    except ValueError:
        return None
    if not s.LIVEKIT_API_KEY or not s.LIVEKIT_API_SECRET or not valid_url or parsed_url.username or parsed_url.password:
        return None
    return livekit_url, parsed_url


def _get_livekit_api_base(parsed_url):
    configured_api_url = s.LIVEKIT_API_URL.strip()
    if not configured_api_url:
        api_scheme = 'https' if parsed_url.scheme == 'wss' else 'http'
        return parsed_url._replace(scheme=api_scheme, query='', fragment='').geturl().rstrip('/')

    try:
        parsed_api_url = urlsplit(configured_api_url)
        invalid_port = parsed_api_url.port == 0
    except ValueError:
        return None

    if (
        parsed_api_url.scheme not in {'http', 'https'}
        or not parsed_api_url.hostname
        or parsed_api_url.username
        or parsed_api_url.password
        or parsed_api_url.path not in {'', '/'}
        or parsed_api_url.query
        or parsed_api_url.fragment
        or invalid_port
    ):
        return None
    return parsed_api_url._replace(path='', query='', fragment='').geturl().rstrip('/')


def _get_citizens_audio_profile(user):
    return Uzytkownik.objects.only('pk', 'citizens_audio_muted', 'citizens_audio_joined', 'citizens_audio_disconnect_generation').filter(uid_id=user.pk).first()


def _citizens_audio_state(profile):
    preference = profile.citizens_audio_muted if profile else None
    return {
        'muted': True if preference is None else preference,
        'preference_configured': preference is not None,
        'joined': bool(profile.citizens_audio_joined) if profile else False,
        'disconnect_generation': profile.citizens_audio_disconnect_generation if profile else 0,
    }


def _broadcast_citizens_audio_mute(user_id, muted):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(f'user_{user_id}', {'type': 'citizens_audio_mute_updated', 'muted': muted})
    except Exception:
        log.warning('Could not broadcast citizens audio mute preference for user %s.', user_id, exc_info=True)


def _broadcast_citizens_audio_disconnect(user_id, generation):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(f'user_{user_id}', {'type': 'citizens_audio_disconnect_all', 'generation': generation})
    except Exception:
        log.warning('Could not broadcast citizens audio disconnect for user %s.', user_id, exc_info=True)


def _broadcast_citizens_audio_room_state(state):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            citizens_audio_room_state_group_name(), {'type': 'citizens_audio_room_state_updated', 'room_active': bool(state.get('room_active')), 'ready_account_count': int(state.get('ready_account_count', 0))}
        )
    except Exception:
        log.warning('Could not broadcast citizens audio room state.', exc_info=True)


def _broadcast_citizens_audio_floor(state):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            citizens_audio_room_state_group_name(),
            {'type': 'citizens_audio_floor_updated', 'speaker_key': state.get('speaker_key', ''), 'expires_in_ms': int(state.get('expires_in_ms', 0) or 0), 'updated_at': int(state.get('updated_at', 0) or 0)},
        )
    except Exception:
        log.warning('Could not broadcast citizens audio floor state.', exc_info=True)


def _get_citizens_audio_room_service_credentials():
    room_name = citizens_audio_room_name()
    livekit_config = _get_livekit_config()
    if not room_name or not livekit_config:
        return None
    _, parsed_url = livekit_config
    api_base = _get_livekit_api_base(parsed_url)
    if not api_base:
        return None
    issued_at = int(timezone.now().timestamp())
    api_token = jwt.encode(
        {'iss': s.LIVEKIT_API_KEY, 'sub': 'citizens-audio-service', 'iat': issued_at, 'nbf': issued_at - 5, 'exp': issued_at + 5 * 60, 'video': {'roomAdmin': True, 'room': room_name}},
        s.LIVEKIT_API_SECRET,
        algorithm='HS256',
    )
    return room_name, api_base, {'Authorization': f'Bearer {api_token}'}


def _list_citizens_audio_participants(credentials):
    if not credentials:
        return []
    room_name, api_base, headers = credentials
    try:
        response = httpx.post(f'{api_base}/twirp/livekit.RoomService/ListParticipants', json={'room': room_name}, headers=headers, timeout=2)
        response.raise_for_status()
        payload = response.json()
        participants = payload.get('participants', []) if isinstance(payload, dict) else []
        return [participant for participant in participants if isinstance(participant, dict) and isinstance(participant.get('identity'), str)]
    except (httpx.HTTPError, ValueError, TypeError):
        log.warning('Could not retrieve citizens audio room participants.')
        return []


def _remove_citizens_audio_user_participants(user_id):
    credentials = _get_citizens_audio_room_service_credentials()
    if not credentials:
        return
    room_name, api_base, headers = credentials
    own_presence_key = citizens_audio_presence_key(user_id)
    for participant in _list_citizens_audio_participants(credentials):
        identity = participant['identity']
        match = CITIZENS_AUDIO_IDENTITY_PATTERN.fullmatch(identity)
        if not match or match.group(1) != own_presence_key:
            continue
        try:
            response = httpx.post(f'{api_base}/twirp/livekit.RoomService/RemoveParticipant', json={'room': room_name, 'identity': identity}, headers=headers, timeout=2)
            response.raise_for_status()
        except httpx.HTTPError:
            log.warning('Could not remove a citizens audio participant for user %s.', user_id, exc_info=True)


@login_required
@require_GET
@never_cache
def citizens_audio_token(request: HttpRequest):
    if not request.user.is_active:
        return JsonResponse({'error': 'audio_unavailable'}, status=403)

    livekit_config = _get_livekit_config()
    if not livekit_config:
        return JsonResponse({'error': 'audio_unavailable'}, status=503)
    livekit_url, _ = livekit_config

    session_id = request.GET.get('session_id', '')
    if not re.fullmatch(r'[a-f0-9]{32}', session_id):
        return JsonResponse({'error': 'audio_not_ready'}, status=409)
    try:
        if not citizens_audio_session_can_connect(citizens_audio_room_name(), session_id, request.user.pk):
            return JsonResponse({'error': 'audio_not_ready'}, status=409)
    except Exception:
        log.warning('Could not validate citizens audio readiness for user %s.', request.user.pk, exc_info=True)
        return JsonResponse({'error': 'audio_state_unavailable'}, status=503)

    issued_at = int(timezone.now().timestamp())
    presence_key = citizens_audio_presence_key(request.user.pk)
    room_name = citizens_audio_room_name()

    # Exactly one live session per (room, user) owns the media lease. The owner
    # publishes the microphone and plays remote audio; other sessions stay
    # passive but may still publish screen share video.
    is_owner = _claim_audio_ownership(room_name, request.user.pk, session_id)
    publish_sources = ['microphone', 'screen_share', 'screen_share_audio'] if is_owner else ['screen_share', 'screen_share_audio']

    claims = {
        'iss': s.LIVEKIT_API_KEY,
        'sub': f'citizens-audio-{presence_key}-{get_random_string(32)}',
        'name': user_display_name(request.user),
        'iat': issued_at,
        'nbf': issued_at - 5,
        'exp': issued_at + 10 * 60,
        'video': {'roomJoin': True, 'room': room_name, 'canPublish': True, 'canPublishSources': publish_sources, 'canPublishData': False, 'canSubscribe': True},
    }
    token = jwt.encode(claims, s.LIVEKIT_API_SECRET, algorithm='HS256')
    profile = _get_citizens_audio_profile(request.user)
    return JsonResponse(
        {
            'url': livekit_url,
            'token': token,
            'presence_key': presence_key,
            'capture_options': s.CITIZENS_AUDIO_CAPTURE_OPTIONS,
            **_citizens_audio_state(profile),
            'is_owner': is_owner,
            'floor': get_citizens_audio_floor_state(room_name),
        }
    )


@login_required
@require_http_methods(['GET', 'POST'])
@never_cache
def citizens_audio_preference(request: HttpRequest):
    if not request.user.is_active:
        return JsonResponse({'error': 'audio_unavailable'}, status=403)

    profile = _get_citizens_audio_profile(request.user)
    if profile is None:
        return JsonResponse({'error': 'audio_unavailable'}, status=503)

    if request.method == 'GET':
        return JsonResponse(_citizens_audio_state(profile))

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'invalid_preference'}, status=400)

    if not isinstance(payload, dict) or type(payload.get('muted')) is not bool:
        return JsonResponse({'error': 'invalid_preference'}, status=400)
    if 'joined' in payload and payload['joined'] is not True:
        return JsonResponse({'error': 'invalid_preference'}, status=400)
    initialize = payload.get('initialize', False)
    if type(initialize) is not bool:
        return JsonResponse({'error': 'invalid_preference'}, status=400)
    joined_requested = payload.get('joined') is True
    if joined_requested and type(payload.get('disconnect_generation')) is not int:
        return JsonResponse({'error': 'invalid_preference'}, status=400)

    if joined_requested:
        joined_updated = Uzytkownik.objects.filter(pk=profile.pk, citizens_audio_disconnect_generation=payload['disconnect_generation']).update(citizens_audio_joined=True)
        profile.refresh_from_db(fields=['citizens_audio_disconnect_generation', 'citizens_audio_joined'])
        if not joined_updated and (profile.citizens_audio_disconnect_generation != payload['disconnect_generation'] or not profile.citizens_audio_joined):
            return JsonResponse({'error': 'session_expired', 'disconnect_generation': profile.citizens_audio_disconnect_generation}, status=409)

    muted = payload['muted']
    if initialize:
        muted_changed = Uzytkownik.objects.filter(pk=profile.pk, citizens_audio_muted__isnull=True).update(citizens_audio_muted=muted)
        profile.refresh_from_db(fields=['citizens_audio_muted'])
    else:
        muted_changed = profile.citizens_audio_muted != muted
        if muted_changed:
            Uzytkownik.objects.filter(pk=profile.pk).update(citizens_audio_muted=muted)
            profile.citizens_audio_muted = muted

    canonical_muted = profile.citizens_audio_muted
    if canonical_muted is None:
        canonical_muted = True
    else:
        canonical_muted = bool(canonical_muted)
    if muted_changed:
        _broadcast_citizens_audio_mute(request.user.pk, canonical_muted)

    return JsonResponse(_citizens_audio_state(profile))


@login_required
@require_POST
@never_cache
def citizens_audio_leave_all(request: HttpRequest):
    if not request.user.is_active:
        return JsonResponse({'error': 'audio_unavailable'}, status=403)

    profile = _get_citizens_audio_profile(request.user)
    if profile is None:
        return JsonResponse({'error': 'audio_unavailable'}, status=503)

    Uzytkownik.objects.filter(pk=profile.pk).update(citizens_audio_disconnect_generation=F('citizens_audio_disconnect_generation') + 1, citizens_audio_joined=False)
    profile.refresh_from_db(fields=['citizens_audio_disconnect_generation', 'citizens_audio_joined'])
    generation = profile.citizens_audio_disconnect_generation
    try:
        state = remove_citizens_audio_user_sessions(citizens_audio_room_name(), request.user.pk)
        if state.pop('state_changed', False):
            _broadcast_citizens_audio_room_state(state)
    except Exception:
        log.warning('Could not clear citizens audio readiness for user %s.', request.user.pk, exc_info=True)
    # Release the audio ownership lease for this user so another session can take over.
    _release_audio_ownership(citizens_audio_room_name(), request.user.pk)
    _broadcast_citizens_audio_disconnect(request.user.pk, generation)
    _remove_citizens_audio_user_participants(request.user.pk)
    return JsonResponse({'disconnect_generation': generation})


@login_required
@require_POST
@never_cache
def citizens_audio_floor(request: HttpRequest):
    if not request.user.is_active:
        return JsonResponse({'error': 'audio_unavailable'}, status=403)
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'invalid_floor'}, status=400)
    if not isinstance(payload, dict) or not isinstance(payload.get('session_id'), str) or not re.fullmatch(r'[a-f0-9]{32}', payload['session_id']) or type(payload.get('speaking')) is not bool:
        return JsonResponse({'error': 'invalid_floor'}, status=400)
    room_name = citizens_audio_room_name()
    if not room_name:
        return JsonResponse({'error': 'audio_unavailable'}, status=503)
    try:
        state = update_citizens_audio_floor(room_name, payload['session_id'], request.user.pk, citizens_audio_presence_key(request.user.pk), payload['speaking'])
    except ValueError:
        return JsonResponse({'error': 'session_expired'}, status=409)
    except Exception:
        log.warning('Could not update citizens audio floor for user %s.', request.user.pk, exc_info=True)
        return JsonResponse({'error': 'audio_state_unavailable'}, status=503)
    _broadcast_citizens_audio_floor(state)
    return JsonResponse(state)


@login_required
@require_GET
@never_cache
def citizens_audio_presence(request: HttpRequest):
    if not request.user.is_active:
        return JsonResponse({'present': False, 'presence_keys': [], 'microphone_states': {}, 'qualities': {}, 'ready_account_count': 0, 'room_active': False}, status=403)
    own_presence_key = citizens_audio_presence_key(request.user.pk)
    room_name = citizens_audio_room_name()
    try:
        state = get_citizens_audio_state(room_name) if room_name else {}
    except Exception:
        log.warning('Could not retrieve citizens audio readiness.')
        return JsonResponse({'error': 'audio_state_unavailable'}, status=503)
    if state.pop('state_changed', False):
        _broadcast_citizens_audio_room_state(state)
    microphone_states = state.get('microphone_states', {})
    qualities = state.get('qualities', {})
    presence_keys = sorted(key for key in microphone_states if key != own_presence_key)
    return JsonResponse(
        {
            'present': bool(presence_keys),
            'presence_keys': presence_keys,
            'microphone_states': {key: microphone_states[key] for key in presence_keys},
            'qualities': {key: qualities[key] for key in presence_keys if key in qualities},
            'ready_account_count': state.get('ready_account_count', 0),
            'room_active': state.get('room_active', False),
            'floor': get_citizens_audio_floor_state(room_name),
        }
    )


@login_required
@require_POST
@never_cache
def citizens_audio_session(request: HttpRequest):
    if not request.user.is_active:
        return JsonResponse({'error': 'audio_unavailable'}, status=403)
    profile = _get_citizens_audio_profile(request.user)
    room_name = citizens_audio_room_name()
    if profile is None or not room_name:
        return JsonResponse({'error': 'audio_unavailable'}, status=503)
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'invalid_session'}, status=400)
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get('session_id'), str)
        or not re.fullmatch(r'[a-f0-9]{32}', payload['session_id'])
        or type(payload.get('ready')) is not bool
        or type(payload.get('microphone_enabled')) is not bool
        or type(payload.get('disconnect_generation')) is not int
        or type(payload.get('handoff', False)) is not bool
        or (payload.get('connection_quality') is not None and payload['connection_quality'] not in AUDIO_CONNECTION_QUALITY_VALUES)
    ):
        return JsonResponse({'error': 'invalid_session'}, status=400)
    generation = profile.citizens_audio_disconnect_generation
    if payload['ready'] and payload['disconnect_generation'] != generation:
        return JsonResponse({'error': 'session_expired', 'disconnect_generation': generation}, status=409)
    try:
        state = update_citizens_audio_session(
            room_name,
            payload['session_id'],
            request.user.pk,
            citizens_audio_presence_key(request.user.pk),
            payload['ready'],
            payload['microphone_enabled'],
            payload.get('handoff', False),
            payload.get('connection_quality'),
        )
    except ValueError:
        return JsonResponse({'error': 'invalid_session'}, status=409)
    except Exception:
        log.warning('Could not update citizens audio readiness for user %s.', request.user.pk, exc_info=True)
        return JsonResponse({'error': 'audio_state_unavailable'}, status=503)
    if state.pop('state_changed', False):
        _broadcast_citizens_audio_room_state(state)
    # The heartbeat renews the owner's lease and lets a passive session claim
    # ownership once the previous owner's lease has expired. A handoff
    # heartbeat is the session's last one before the page unloads, so it must
    # not renew the lease; when this session holds it, the lease is released
    # instead, letting the restored successor claim ownership right away
    # instead of waiting out the full TTL as a passive participant.
    if payload.get('handoff'):
        _release_audio_ownership_if_owner(room_name, request.user.pk, payload['session_id'])
        is_owner = False
    else:
        is_owner = payload['ready'] and _claim_audio_ownership(room_name, request.user.pk, payload['session_id'])
    return JsonResponse({'room_active': state['room_active'], 'ready_account_count': state['ready_account_count'], 'disconnect_generation': generation, 'is_owner': is_owner})
