import json
import logging
from datetime import datetime as dt_datetime
from datetime import timezone as dt_timezone

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from meetings.services import transcription as transcription_service
from obywatele.services import citizens_audio_room_name, peek_citizens_audio_state

log = logging.getLogger(__name__)


def _transcription_availability():
    room_name = citizens_audio_room_name()
    try:
        room_state = peek_citizens_audio_state(room_name) if room_name else {}
    except Exception:
        log.warning('Could not retrieve citizens audio readiness for transcription.', exc_info=True)
        room_state = {}
    room_active = bool(room_state.get('room_active'))
    return {'room_active': room_active, 'ready_account_count': int(room_state.get('ready_account_count', 0) or 0), 'can_activate': transcription_service.asr_configured() and room_active}


def _transcription_response_state(state=None):
    return {**(state or transcription_service.get_state()), **_transcription_availability()}


@login_required
@require_http_methods(['GET'])
def transcription_state(request: HttpRequest):
    """Current meeting-transcription state for the topbar toggle."""
    return JsonResponse(_transcription_response_state())


@login_required
@require_http_methods(['POST'])
def transcription_toggle(request: HttpRequest):
    """Global on/off switch for meeting transcription; any logged-in user may toggle."""
    try:
        payload = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'invalid_json'}, status=400)
    active = payload.get('active')
    if not isinstance(active, bool):
        return JsonResponse({'error': 'missing_active'}, status=400)
    if active:
        availability = _transcription_availability()
        if not availability['can_activate']:
            return JsonResponse({**transcription_service.get_state(), **availability})
    state = transcription_service.set_active(active, request.user)
    return JsonResponse(_transcription_response_state(state))


@login_required
@require_http_methods(['POST'])
def transcription_segment(request: HttpRequest):
    """Accept one WAV audio segment, transcribe it and append to the daily document."""
    if transcription_service.silence_exceeded():
        transcription_service.set_active(False, request.user, auto=True)
        return JsonResponse({'error': 'inactive'}, status=409)
    if not transcription_service.accepts_segments():
        log.info('Transcription segment rejected as inactive (user %s)', request.user.pk)
        return JsonResponse({'error': 'inactive'}, status=409)
    if not transcription_service.asr_configured():
        log.warning('Transcription segment rejected: ASR not configured')
        return JsonResponse({'error': 'asr_not_configured'}, status=503)

    try:
        content_length = int(request.META.get('CONTENT_LENGTH') or 0)
    except ValueError:
        content_length = 0
    if content_length <= 0 or content_length > transcription_service.MAX_SEGMENT_BYTES + 1024:
        log.warning('Transcription segment rejected: invalid size %s', content_length)
        return JsonResponse({'error': 'invalid_size'}, status=400)
    if not request.body:
        return JsonResponse({'error': 'empty'}, status=400)

    session_id = (request.POST.get('session_id') or request.GET.get('session_id') or '')[:64]
    try:
        seq = int(request.POST.get('seq') or request.GET.get('seq') or 0)
    except (TypeError, ValueError):
        return JsonResponse({'error': 'invalid_seq'}, status=400)
    if seq < 0 or seq > 100000:
        return JsonResponse({'error': 'invalid_seq'}, status=400)
    try:
        recorded_at = float(request.POST.get('ts') or request.GET.get('ts') or 0) or None
    except (TypeError, ValueError):
        recorded_at = None
    if recorded_at is not None:
        recorded_at = dt_datetime.fromtimestamp(recorded_at, tz=dt_timezone.utc)

    path = transcription_service.save_segment(request.user, session_id, seq, request.body)
    log.info('Transcription segment received: user=%s seq=%s bytes=%s', request.user.pk, seq, len(request.body))
    try:
        text = transcription_service.process_segment(request.user, path, recorded_at=recorded_at)
    except Exception:
        log.exception('Meeting transcription failed for user %s segment %s', request.user.pk, path.name)
        return JsonResponse({'error': 'transcription_failed'}, status=502)
    log.info('Transcription segment done: user=%s seq=%s chars=%s', request.user.pk, seq, len(text))
    return JsonResponse({'ok': True, 'chars': len(text)})


def _meeting_room():
    from chat.models import Room

    return Room.objects.filter(system_key='meeting').first()


@login_required
def index(request: HttpRequest):
    """The shared meeting workspace: current topic, media controls and the meeting chat."""
    from django.conf import settings as django_settings

    from chat.i18n import get_translations as get_chat_translations
    from meetings.services import topic as topic_service
    from tasks.models import Task

    candidates = Task.objects.in_realization().select_related('category').order_by('title')
    return render(
        request,
        'meetings/index.html',
        {
            'chat_room': _meeting_room(),
            'MESSAGE_MAX_LENGTH': django_settings.MESSAGE_MAX_LENGTH,
            'ec_translations': get_chat_translations(),
            'topic': topic_service.current_topic(),
            'topic_candidates': candidates,
            'can_change_topic': topic_service.user_can_change_topic(request.user),
        },
    )


@login_required
@require_http_methods(['GET'])
def topic_state(request: HttpRequest):
    """Current meeting topic for every member; `can_change` depends on voice participation."""
    from meetings.services import topic as topic_service

    topic = topic_service.current_topic()
    return JsonResponse({'topic': topic, 'version': topic_service.current_version(), 'can_change': topic_service.user_can_change_topic(request.user)})


@login_required
@require_http_methods(['GET'])
def presence(request: HttpRequest):
    """Meeting participants with microphone and floor state for the meetings page."""
    from meetings.services.presence import meeting_participants

    return JsonResponse({'participants': meeting_participants(request.user)})


@login_required
@require_http_methods(['POST'])
def topic_set(request: HttpRequest):
    """Switch the discussed activity. Restricted to participants of the voice conversation."""
    from meetings.services import topic as topic_service

    if not topic_service.user_can_change_topic(request.user):
        return JsonResponse({'error': 'not_a_participant'}, status=403)
    try:
        payload = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'invalid_json'}, status=400)
    task_id = payload.get('task_id')
    if not isinstance(task_id, int) or isinstance(task_id, bool):
        return JsonResponse({'error': 'invalid_task'}, status=400)
    try:
        topic = topic_service.set_topic(task_id, request.user)
    except ValueError:
        return JsonResponse({'error': 'task_not_in_realization'}, status=400)
    except TimeoutError:
        return JsonResponse({'error': 'topic_busy'}, status=503)
    return JsonResponse({'topic': topic, 'version': topic['version'], 'can_change': True})


@login_required
@require_http_methods(['POST'])
def topic_clear(request: HttpRequest):
    """Clear the current topic. Restricted to participants of the voice conversation."""
    from meetings.services import topic as topic_service

    if not topic_service.user_can_change_topic(request.user):
        return JsonResponse({'error': 'not_a_participant'}, status=403)
    try:
        version = topic_service.clear_topic(request.user)
    except TimeoutError:
        return JsonResponse({'error': 'topic_busy'}, status=503)
    return JsonResponse({'topic': None, 'version': version, 'can_change': True})
