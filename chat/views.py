import io
import json
import logging
import os
import uuid
from datetime import datetime as dt_datetime
from datetime import timedelta as td
from datetime import timezone as dt_timezone

from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import IntegrityError
from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Lower
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from PIL import Image

from chat.forms import GuestMessageForm, RoomForm
from chat.i18n import get_translations
from chat.models import Message, Room
from chat.room_repository import ChatRoomRepository
from chat.services import send_message
from core.services import transcription as transcription_service
from obywatele.services import citizens_audio_room_name, peek_citizens_audio_state
from site_settings.params import get_param

from .federation import FEDERATION_MAX_BODY, FEDERATION_SOURCE, get_configured_room, get_federation_inbound_secret, make_federation_message_id, validate_incoming_payload, verify_federation_request

log = logging.getLogger(__name__)


@login_required
def open_dm(request: HttpRequest, pk: int):
    target = get_object_or_404(User, pk=pk, is_active=True)
    if target == request.user:
        return redirect('chat:chat')

    room = Room.get_or_create_for_users(request.user, target)

    if room.archived:
        room.archived = False
        room.save(update_fields=['archived'])

    return redirect(f"{reverse('chat:chat')}#room_id={room.id}")


@login_required
def search_rooms(request: HttpRequest):
    query = (request.GET.get('q') or '').strip()
    if not query:
        return JsonResponse({'rooms': []})

    rooms = Room.objects.filter(public=True, title__icontains=query).order_by(Lower('title')).values('id', 'title', 'archived')[:20]
    return JsonResponse({'rooms': list(rooms)})


@login_required
@require_http_methods(['GET'])
def mention_suggestion(request: HttpRequest, room_id: int):
    room = get_object_or_404(Room, pk=room_id, allowed=request.user)
    query = (request.GET.get('q') or '').strip()[:64]
    users = room.allowed.filter(is_active=True).exclude(pk=request.user.pk)
    matches = list(users.filter(Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query)).order_by('pk')[:2])
    user = matches[0] if len(matches) == 1 else None
    return JsonResponse({'user': {'username': user.username, 'name': user.get_full_name() or user.username} if user else None})


@login_required
def add_room(request: HttpRequest):
    """
    Add public chat room
    """
    if request.method != 'POST':
        return render(request, 'chat/add.html', {'form': RoomForm()})

    form = RoomForm(request.POST)
    if not form.is_valid():
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            errors = form.errors.get('title', [])
            return JsonResponse({'error': errors[0] if errors else _('Invalid room name.')}, status=400)
        return render(request, 'chat/add.html', {'form': form})

    room = form.save(commit=False)
    room.last_activity = timezone.now()
    room.save()

    # Allow active user access to the new public room
    active_users = User.objects.filter(is_active=True)
    room.allowed.set(active_users)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'room_id': room.id})
    return redirect(f"{reverse('chat:chat')}#room_id={room.id}")


def _public_room_prefetch():
    # Public rooms can have hundreds of `allowed` users — keep that prefetch lean.
    return [Prefetch('allowed', queryset=User.objects.only('id', 'username')), Prefetch('muted_by', queryset=User.objects.only('id'))]


def _private_room_prefetch():
    # Private (DM) rooms need the other user's avatar — pull uzytkownik in the same query.
    return [Prefetch('allowed', queryset=User.objects.select_related('uzytkownik')), Prefetch('muted_by', queryset=User.objects.only('id'))]


@login_required
def chat(request: HttpRequest):
    """
    Root page view. This is essentially a single-page app, if you ignore the
    login and admin parts.
    """
    base_rooms = (
        Room.objects.filter(allowed=request.user.id)
        .select_related('last_message_sender')
        .annotate(
            messages_count=Count('messages'),
            is_seen=~Exists(Message.objects.filter(room_id=OuterRef('pk')).exclude(room__seen_by=request.user).exclude(sender_id=request.user.id).exclude(read_by__user_id=request.user.id)),
            last_message_author_label=Subquery(Message.objects.filter(room_id=OuterRef('pk')).order_by('-pk').values('sender_display_name')[:1]),
        )
        .order_by(Lower('title'))
    )

    public_rooms_active = base_rooms.filter(public=True, archived=False, source_app='').prefetch_related(*_public_room_prefetch())
    public_rooms_archived = base_rooms.filter(public=True, archived=True, source_app='').prefetch_related(*_public_room_prefetch())

    private_active = base_rooms.one_to_one().filter(archived=False).prefetch_related(*_private_room_prefetch())
    private_archived = base_rooms.one_to_one().filter(archived=True).prefetch_related(*_private_room_prefetch())

    tasks_tree_active = base_rooms.filter(source_app='tasks', archived=False).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')
    tasks_tree_archived = base_rooms.filter(source_app='tasks', archived=True).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')

    votes_tree_active = base_rooms.filter(source_app='glosowania', archived=False).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')
    votes_tree_archived = base_rooms.filter(source_app='glosowania', archived=True).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')

    posts_tree_active = base_rooms.filter(source_app='board', archived=False).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')
    posts_tree_archived = base_rooms.filter(source_app='board', archived=True).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')

    surveys_tree_active = base_rooms.filter(source_app='ankiety', archived=False).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')
    surveys_tree_archived = base_rooms.filter(source_app='ankiety', archived=True).prefetch_related(*_public_room_prefetch()).order_by('source_object_id')

    federated_active = base_rooms.filter(source_app=FEDERATION_SOURCE, archived=False).prefetch_related(*_public_room_prefetch()).order_by(Lower('title'))
    federated_archived = base_rooms.filter(source_app=FEDERATION_SOURCE, archived=True).prefetch_related(*_public_room_prefetch()).order_by(Lower('title'))

    room_sections = {
        'public': (public_rooms_active, public_rooms_archived),
        'tasks': (tasks_tree_active, tasks_tree_archived),
        'votes': (votes_tree_active, votes_tree_archived),
        'documents': (posts_tree_active, posts_tree_archived),
        'surveys': (surveys_tree_active, surveys_tree_archived),
        'federated': (federated_active, federated_archived),
        'private': (private_active, private_archived),
    }
    rooms = [room for groups in room_sections.values() for group in groups for room in group]
    unread_counts = ChatRoomRepository(request.user).get_unread_message_counts_for_rooms_sync([room.pk for room in rooms])
    for room in rooms:
        room.unread_message_count = unread_counts.get(room.pk, 0)
    chat_section_unread_counts = {section: sum(room.unread_message_count for group in groups for room in group) for section, groups in room_sections.items()}

    return render(
        request,
        "chat/chat.html",
        {
            'translations': get_translations(),
            'public_rooms_active': public_rooms_active,
            'public_rooms_archived': public_rooms_archived,
            'tasks_tree_active': tasks_tree_active,
            'tasks_tree_archived': tasks_tree_archived,
            'votes_tree_active': votes_tree_active,
            'votes_tree_archived': votes_tree_archived,
            'posts_tree_active': posts_tree_active,
            'posts_tree_archived': posts_tree_archived,
            'surveys_tree_active': surveys_tree_active,
            'surveys_tree_archived': surveys_tree_archived,
            'federated_active': federated_active,
            'federated_archived': federated_archived,
            'private_active': private_active,
            'private_archived': private_archived,
            'chat_section_unread_counts': chat_section_unread_counts,
            'user': request.user,
            'ARCHIVE_PUBLIC_CHAT_ROOM': td(days=get_param('archive_public_chat_room')).days,
            'DELETE_PUBLIC_CHAT_ROOM': td(days=get_param('delete_public_chat_room')).days,
            'MESSAGE_MAX_LENGTH': settings.MESSAGE_MAX_LENGTH,
        },
    )


def check_image_type(file_path):
    try:
        with Image.open(file_path) as img:
            return img.format.lower()
    except Exception:
        return None


MAX_LONG_SIDE = 1920


@login_required
def upload_image(request: HttpRequest):
    filenames = []
    for image in request.FILES.getlist('images'):
        if check_image_type(image) is None:
            return JsonResponse({'error': 'bad type'})

        image.seek(0)
        if image.size > (settings.UPLOAD_IMAGE_MAX_SIZE_MB * 1000000):
            return JsonResponse({'error': 'file too big'})

        image.seek(0)
        with Image.open(image) as img:
            img = img.convert('RGBA') if img.mode in ('RGBA', 'LA', 'P') else img.convert('RGB')
            if max(img.width, img.height) > MAX_LONG_SIDE:
                img.thumbnail((MAX_LONG_SIDE, MAX_LONG_SIDE), Image.LANCZOS)

            buffer = io.BytesIO()
            img.save(buffer, format='WEBP', quality=85, method=4)
            file_bytes = buffer.getvalue()

        filename = f"{uuid.uuid4()}.webp"
        path = default_storage.save(f"uploads/{filename}", ContentFile(file_bytes))
        filenames.append(os.path.basename(path))

    return JsonResponse({'filenames': filenames})


@login_required
def unread_count(request: HttpRequest):
    count = ChatRoomRepository(request.user).get_unread_count_sync()
    return JsonResponse({"count": count})


@login_required
def rename_room(request: HttpRequest, room_id: int):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    try:
        new_title = (json.loads(request.body).get('title') or '').strip()
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    room = get_object_or_404(Room, id=room_id, public=True, protected=False)
    if not room.allowed.filter(id=request.user.id).exists():
        return JsonResponse({'error': 'Access denied'}, status=403)

    form = RoomForm(data={'title': new_title}, instance=room)
    if not form.is_valid():
        errors = form.errors.get('title', [])
        return JsonResponse({'error': errors[0] if errors else 'Błąd walidacji.'}, status=400)

    old_title = Room.objects.get(id=room_id).title
    room = form.save()
    if room.title != old_title:
        log.info(f"Room {room_id} renamed from '{old_title}' to '{room.title}' by user {request.user.id}")
        async_to_sync(send_message)(room, f'📝 {request.user.username} zmienił(a) nazwę pokoju z "{old_title}" na "{room.title}".', sender=None, anonymous=False, linkify=False)
    return JsonResponse({'success': True, 'title': room.title})


@require_http_methods(['GET'])
def federation_info(request: HttpRequest):
    from .federation import local_instance_name, local_instance_url

    source_url = request.GET.get('source_url')
    return JsonResponse({'name': local_instance_name(), 'url': local_instance_url(), 'accepts_source_url': bool(source_url and get_configured_room(source_url) and get_federation_inbound_secret(source_url))})


@csrf_exempt
@require_http_methods(['POST'])
def federation_message(request: HttpRequest):
    if len(request.body) > FEDERATION_MAX_BODY:
        return JsonResponse({'error': 'payload_too_large'}, status=413)
    try:
        payload = json.loads(request.body)
        source_url, source_message_id, sender_name, message_text = validate_incoming_payload(payload)
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({'error': 'invalid_payload'}, status=400)

    if not verify_federation_request(request, source_url):
        return JsonResponse({'error': 'unauthorized'}, status=401)

    room = get_configured_room(source_url)
    if room is None:
        return JsonResponse({'error': 'instance_not_configured'}, status=403)

    federation_message_id = make_federation_message_id(source_url, source_message_id)
    if Message.objects.filter(federation_message_id=federation_message_id).exists():
        return JsonResponse({'accepted': True, 'duplicate': True})

    try:
        async_to_sync(send_message)(
            room,
            message_text,
            sender=None,
            anonymous=False,
            sender_display_name=sender_name[:255],
            federation_message_id=federation_message_id,
            federation_source_url=source_url,
            federation_source_message_id=source_message_id,
            propagate_federated=False,
        )
    except IntegrityError:
        return JsonResponse({'accepted': True, 'duplicate': True})
    return JsonResponse({'accepted': True})


@require_http_methods(['GET', 'POST'])
def guest_message(request: HttpRequest):
    """Anonymous guest message submission to the Inbox room."""
    if request.method == 'POST':
        form = GuestMessageForm(request.POST)
        if form.is_valid():
            # Rate limit by remote IP
            remote_ip = request.META.get('REMOTE_ADDR') or 'unknown'
            cache_key = f'guest_message_limit:{remote_ip}'
            attempts = cache.get(cache_key, 0)
            if attempts >= 3:
                form.add_error(None, _('Too many messages. Please try again later.'))
            else:
                inbox = Room.objects.filter(system_key='inbox', public=True).first()
                if inbox is None:
                    form.add_error(None, _('The public inbox is not available at the moment.'))
                else:
                    message_text = f"Od: {form.cleaned_data['guest_name']} ({form.cleaned_data['guest_email']})\n\n{form.cleaned_data['message']}"
                    async_to_sync(send_message)(inbox, message_text, sender=None, anonymous=True, guest_email=form.cleaned_data['guest_email'], guest_name=form.cleaned_data['guest_name'], linkify=True)
                    cache.set(cache_key, attempts + 1, timeout=300)
                    return render(request, 'chat/guest_message.html', {'form': GuestMessageForm(), 'sent': True})
    else:
        form = GuestMessageForm()

    return render(request, 'chat/guest_message.html', {'form': form, 'sent': False})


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
