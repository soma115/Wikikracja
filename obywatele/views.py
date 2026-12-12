import json
import logging
import re
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

import django.contrib.messages as messages
import httpx
import jwt
from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed, user_signed_up
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings as s
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.contrib.messages import error, success
from django.core.mail import send_mail
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import DatabaseError, transaction
from django.db.models import Case, Count, F, IntegerField, Q, Sum, Value, When
from django.dispatch import receiver
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.crypto import get_random_string, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import check_for_language, override
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from chat.i18n import get_translations as get_chat_translations
from chat.models import Room
from chat.room_repository import ChatRoomRepository
from chat.services import get_user_public_message_rows
from core.services.notifications import clear_notifications_unsubscribe, unsubscribe_user_notifications, user_from_unsubscribe_token
from core.signals import citizen_proposed
from core.utils import default_toolbar_views, get_user_language
from obywatele.forms import AvatarForm, EmailChangeForm, OnboardingDetailsForm, ProfileForm, UserForm, UsernameChangeForm
from obywatele.map_data import build_map_payload, get_map_location_records
from obywatele.map_geocoding import geocode_location, get_cached_coordinates
from obywatele.models import CitizenActivity, DeletionRequest, PrivateNote, Rate, Uzytkownik
from obywatele.services import (
    AUDIO_CONNECTION_QUALITY_VALUES,
    citizens_audio_instance_number,
    citizens_audio_room_state_group_name,
    citizens_audio_session_can_connect,
    get_citizen_activity,
    get_citizen_created_items,
    get_citizens_audio_state,
    invalidate_user_sessions,
    publish_deletion_feedback,
    remove_citizens_audio_user_sessions,
    update_citizens_audio_session,
)
from site_settings.params import get_param
from tasks.activity import get_active_coordinated_tasks_by_user_ids, get_user_tasks

log = logging.getLogger(__name__)

signer = TimestampSigner()
CITIZENS_AUDIO_ROOM_PREFIX = 'citizens-audio-'
CITIZENS_AUDIO_IDENTITY_PATTERN = re.compile(r'^citizens-audio-([a-f0-9]{32})-[A-Za-z0-9]+$')


def citizens_audio_room_name():
    instance_number = citizens_audio_instance_number()
    if not instance_number:
        return ''
    return f'{CITIZENS_AUDIO_ROOM_PREFIX}{instance_number}'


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


def is_email_confirmed_for_candidate(user: User, profile: Uzytkownik) -> bool:
    if profile.polecajacy:
        return True
    return EmailAddress.objects.filter(user=user, email__iexact=user.email, verified=True).exists()


def get_onboarding_user_from_request(request: HttpRequest):
    """
    CRITICAL: Find user for onboarding form access.

    DESIGN NOTE: Three ways to access onboarding form:
    1. Session (immediate after signup) - primary method
    2. Email link with signed token (backup after email confirmation) - overrides session
    3. Fallback for already active users with incomplete onboarding

    Without this logic, users get "Could not find your onboarding account" error.
    """
    # METHOD 1: Session - set immediately after signup
    onboarding_user_id = request.session.get('onboarding_user_id')

    # METHOD 2: Email link with signed token - overrides session if present
    # Token contains uid: signer.sign(uid) -> '<uid>:<timestamp>:<signature>'
    token = request.GET.get('token')
    if token:
        try:
            signed_value = signer.unsign(token, max_age=get_param('delete_inactive_user_after') * 24 * 60 * 60)
            onboarding_user_id = int(signed_value)
            request.session['onboarding_user_id'] = onboarding_user_id
            request.session.modified = True
        except (BadSignature, SignatureExpired, ValueError):
            onboarding_user_id = None
    elif request.user.is_authenticated and request.user.is_active:
        onboarding_user_id = request.user.pk

    if not onboarding_user_id:
        return None

    # Standard path: inactive user (just signed up, not yet approved)
    user = User.objects.filter(pk=onboarding_user_id, is_active=False).first()
    if user:
        return user

    # METHOD 3: Fallback - active user with incomplete onboarding
    # This handles edge cases where user became active but didn't complete onboarding
    user = User.objects.filter(pk=onboarding_user_id).first()
    if user and hasattr(user, 'uzytkownik'):
        profile = user.uzytkownik
        if profile.onboarding_status in [Uzytkownik.OnboardingStatus.EMAIL_ENTERED, Uzytkownik.OnboardingStatus.EMAIL_CONFIRMED]:
            return user

    # METHOD 4: Fallback for already accepted users (is_active=True)
    # Allow access for users who have already been accepted and completed onboarding
    user = User.objects.filter(pk=onboarding_user_id, is_active=True).first()
    if user and hasattr(user, 'uzytkownik'):
        return user

    return None


def population():
    try:
        population = User.objects.filter(is_active=True).count()
        return population
    except DatabaseError:
        log.exception("Could not calculate population.")
        return 0


def required_reputation():
    '''
    Załóżmy, że próg akceptacji wynosi 3.
    W grupie pojawiają się po kolei 1, 2, 3 osoby.
    W takiej sytuacji nikt nie może osiągnąć progu akceptacji wynoszącego 3 bo w grupie są np. 2 osoby.
    Musi więc istnieć mechanizm, który chwilowo obniża próg akceptacji.

    Rozwiązanie:
    populacja - docelowy_próg_akceptacji = chwilowy_próg_akceptacji
    1 - 3 = -2
    2 - 3 = -1
    3 - 3 =  0
    4 - 3 = +1
    5 - 3 = +2
    6 - 3 = +3  # tutaj zaczyna być używany docelowy_próg_akceptacji
    7 - 3 = +3
    8 - 3 = +3

    To rozwiązanie rodzi następny problem:
    Ponieważ próg akceptacji rośnie,
    ale pierwszej osobie w grupie nikt nie dał Akceptuję,
    to po automatycznym podniesieniu progu - pierwsza osoba jest usuwana.

    Stąd bierze się mechanizm automatycznego nadawania istniejącym osobom punktów reputacji:
    grant_automatic_reputation()
    '''
    pop = population()
    acceptance = get_param('acceptance')
    if pop < acceptance * 2:
        return pop - acceptance
    return acceptance


@never_cache
@require_GET
@user_passes_test(lambda user: user.is_authenticated and user.is_active)
def community_map(request: HttpRequest):
    return render(request, 'obywatele/map.html', {'map_data_url': reverse('obywatele:mapa_data'), 'map_tiles_url': s.MAP_TILES_URL, 'map_tiles_attribution': s.MAP_TILES_ATTRIBUTION})


@never_cache
@require_GET
@user_passes_test(lambda user: user.is_authenticated and user.is_active)
def community_map_data(request: HttpRequest):
    records = get_map_location_records()
    coordinate_resolver = get_cached_coordinates
    if s.MAP_GEOCODING_ENABLED:
        coordinate_resolver = geocode_location
    payload = build_map_payload(records, coordinate_resolver, show_details=True)
    profile_url = reverse('obywatele:obywatele_szczegoly', kwargs={'pk': request.user.pk})
    origin_marker = next((marker for marker in payload['markers'] if any(item.get('url') == profile_url for item in marker['items'])), None)
    payload['origin'] = {'lat': origin_marker['latitude'], 'lon': origin_marker['longitude']} if origin_marker else None
    return JsonResponse(payload)


@login_required
def parameters(request: HttpRequest):
    return render(request, 'obywatele/parameters.html', {'population': population(), 'acceptance': get_param('acceptance'), 'delete_inactive_user_after': get_param('delete_inactive_user_after')})


@login_required()
def change_email(request: HttpRequest):
    form = EmailChangeForm(request.user)
    if request.method == 'POST':
        form = EmailChangeForm(request.user, request.POST)
        if form.is_valid():
            form.save(request)
            success(request, _('A confirmation link has been sent to your new email address.'))
            return redirect('obywatele:my_profile')
    return render(request, 'obywatele/change_email.html', {'form': form})


@login_required()
def change_username(request: HttpRequest):
    if request.method == 'POST':
        form = UsernameChangeForm(request.user, request.POST)
        if form.is_valid():
            form.save()
            message = _("Your name has been saved.")
            success(request, (message))
            return redirect('obywatele:my_profile')
        else:
            return render(request, 'obywatele/change_username.html', {'form': form})
    else:
        form = UsernameChangeForm(request.user)
    return render(request, 'obywatele/change_username.html', {'form': form})


@login_required
def obywatele(request: HttpRequest):
    allowed_sort_fields = {
        'username': 'username',
        'email': 'email',
        'phone': 'uzytkownik__phone',
        'last_login': 'last_login',
        'city': 'uzytkownik__city',
        'first_name': 'first_name',
        'last_name': 'last_name',
        'joined': 'uzytkownik__data_przyjecia',
    }
    blank_sort_fields = {
        'username': 'username_is_blank',
        'email': 'email_is_blank',
        'phone': 'phone_is_blank',
        'last_login': 'last_login_is_blank',
        'city': 'city_is_blank',
        'first_name': 'first_name_is_blank',
        'last_name': 'last_name_is_blank',
        'joined': 'joined_is_blank',
    }
    default_sort = '-joined'

    now = timezone.now()
    green_since = now - timedelta(minutes=s.PRESENCE_GREEN_MINUTES)
    yellow_since = now - timedelta(days=s.PRESENCE_YELLOW_DAYS)
    aktywnosc = request.GET.get('aktywnosc', '')
    presence_filters = {
        'online': Q(uzytkownik__last_presence_at__gte=green_since),
        '7d': Q(uzytkownik__last_presence_at__lt=green_since, uzytkownik__last_presence_at__gte=yellow_since),
        'nieaktywni': Q(uzytkownik__last_presence_at__lt=yellow_since) | Q(uzytkownik__last_presence_at__isnull=True),
    }

    requested_sort = request.GET.get('sort', default_sort)
    requested_field = requested_sort.lstrip('-')

    if requested_field not in allowed_sort_fields:
        requested_sort = default_sort
        requested_field = default_sort.lstrip('-')

    sort_expression = allowed_sort_fields[requested_field]
    order_prefix = '-' if requested_sort.startswith('-') else ''

    order_by_fields = []
    blank_field = blank_sort_fields.get(requested_field)
    if blank_field:
        order_by_fields.append(blank_field)
    order_by_fields.append(f'{order_prefix}{sort_expression}')
    order_by_fields.append('id')

    uid = (
        User.objects.filter(is_active=True)
        .select_related('uzytkownik', 'uzytkownik__voivodeship')
        .annotate(
            username_is_blank=Case(When(Q(username__isnull=True) | Q(username__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            email_is_blank=Case(When(Q(email__isnull=True) | Q(email__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            phone_is_blank=Case(When(Q(uzytkownik__phone__isnull=True) | Q(uzytkownik__phone__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            last_login_is_blank=Case(When(last_login__isnull=True, then=Value(1)), default=Value(0), output_field=IntegerField()),
            city_is_blank=Case(When(Q(uzytkownik__city__isnull=True) | Q(uzytkownik__city__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            first_name_is_blank=Case(When(Q(first_name__isnull=True) | Q(first_name__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            last_name_is_blank=Case(When(Q(last_name__isnull=True) | Q(last_name__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            joined_is_blank=Case(When(Q(uzytkownik__data_przyjecia__isnull=True), then=Value(1)), default=Value(0), output_field=IntegerField()),
        )
        .order_by(*order_by_fields)
    )
    if aktywnosc in presence_filters:
        uid = uid.filter(presence_filters[aktywnosc])

    req_rep = required_reputation()
    profile_ids = [user.uzytkownik.id for user in uid if hasattr(user, 'uzytkownik')]
    reputation_by_profile = {row['kandydat_id']: row['total'] or 0 for row in Rate.objects.filter(kandydat_id__in=profile_ids).values('kandydat_id').annotate(total=Sum('rate'))}
    try:
        current_profile_id = request.user.uzytkownik.id
    except Uzytkownik.DoesNotExist:
        current_profile_id = None
    personal_ratings = {}
    if current_profile_id is not None:
        personal_ratings = dict(Rate.objects.filter(obywatel_id=current_profile_id, kandydat_id__in=profile_ids).values_list('kandydat_id', 'rate'))

    users_with_reputation = []
    for user in uid:
        if hasattr(user, 'uzytkownik'):
            reputation = reputation_by_profile.get(user.uzytkownik.id, 0)
            user.near_threshold = reputation <= (req_rep + 1)
            user.personal_rated = user.uzytkownik.id in personal_ratings
            personal_rating = personal_ratings.get(user.uzytkownik.id) or 0
            user.personal_acceptance = (personal_rating > 0) - (personal_rating < 0)
        else:
            user.near_threshold = False
            user.personal_rated = False
            user.personal_acceptance = 0

        user.pending_deletion = hasattr(user, 'deletion_request')
        users_with_reputation.append(user)

    coordinated_tasks = get_active_coordinated_tasks_by_user_ids(user.pk for user in users_with_reputation)
    private_rooms = Room.find_private_rooms_for_user_pairs(request.user, [user.pk for user in users_with_reputation if user.pk != request.user.pk])
    unread_counts = ChatRoomRepository(request.user).get_unread_message_counts_for_rooms_sync([room.pk for room in private_rooms.values()])
    for user in users_with_reputation:
        user.coordinated_tasks = coordinated_tasks.get(user.pk, [])
        user.audio_presence_key = citizens_audio_presence_key(user.pk)
        room = private_rooms.get(user.pk)
        user.dm_unread_count = unread_counts.get(room.pk, 0) if room else 0

    _aktywnosc_ctx = aktywnosc if aktywnosc in presence_filters else ''
    sort_param = f'sort={requested_sort}' if requested_sort != default_sort else ''

    context = {
        'uid': users_with_reputation,  # Don't change to 'user' - it will break menu
        'aktywnosc': _aktywnosc_ctx,
        'sort_param': sort_param,
        'toolbar_views': default_toolbar_views(),
    }
    template_name = 'obywatele/_citizens_list_content.html' if request.GET.get('partial') == '1' else 'obywatele/start.html'
    return render(request, template_name, context)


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
    claims = {
        'iss': s.LIVEKIT_API_KEY,
        'sub': f'citizens-audio-{presence_key}-{get_random_string(32)}',
        'iat': issued_at,
        'nbf': issued_at - 5,
        'exp': issued_at + 10 * 60,
        'video': {'roomJoin': True, 'room': room_name, 'canPublish': True, 'canPublishSources': ['microphone'], 'canPublishData': False, 'canSubscribe': True},
    }
    token = jwt.encode(claims, s.LIVEKIT_API_SECRET, algorithm='HS256')
    profile = _get_citizens_audio_profile(request.user)
    return JsonResponse({'url': livekit_url, 'token': token, 'presence_key': presence_key, **_citizens_audio_state(profile)})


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
    _broadcast_citizens_audio_disconnect(request.user.pk, generation)
    _remove_citizens_audio_user_participants(request.user.pk)
    return JsonResponse({'disconnect_generation': generation})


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
    return JsonResponse({'room_active': state['room_active'], 'ready_account_count': state['ready_account_count'], 'disconnect_generation': generation})


@login_required
def poczekalnia(request: HttpRequest):
    # zliczaj_obywateli(request)
    uid = User.objects.filter(is_active=False).select_related('uzytkownik', 'uzytkownik__voivodeship')
    verified_user_ids = set(EmailAddress.objects.filter(user__in=uid, verified=True, email__iexact=F('user__email')).values_list('user_id', flat=True))

    # Get the current user's profile
    try:
        citizen_profile = request.user.uzytkownik
    except Uzytkownik.DoesNotExist:
        error(request, _('Your profile does not exist. Please contact administrator.'))
        return redirect('home:index')

    candidate_profiles = {user.id: user.uzytkownik for user in uid if hasattr(user, 'uzytkownik')}
    candidate_profile_ids = [profile.id for profile in candidate_profiles.values()]
    existing_rates = {rate.kandydat_id: rate for rate in Rate.objects.filter(obywatel=citizen_profile, kandydat_id__in=candidate_profile_ids)}

    # Count explicit ratings per candidate by type. A neutral rating (rate=0)
    # only exists when a citizen explicitly clicked "Indifferent"; we no longer
    # auto-create Rate rows just by viewing the list.
    ratings_positive_map = {row['kandydat_id']: row['total'] for row in Rate.objects.filter(kandydat_id__in=candidate_profile_ids, rate=1).values('kandydat_id').annotate(total=Count('id'))}
    ratings_neutral_map = {row['kandydat_id']: row['total'] for row in Rate.objects.filter(kandydat_id__in=candidate_profile_ids, rate=0).values('kandydat_id').annotate(total=Count('id'))}
    ratings_negative_map = {row['kandydat_id']: row['total'] for row in Rate.objects.filter(kandydat_id__in=candidate_profile_ids, rate=-1).values('kandydat_id').annotate(total=Count('id'))}

    # Process users and add rating directly to each user object for easy access in template
    users_with_ratings = []
    for user in uid:
        candidate_profile = candidate_profiles.get(user.id)
        if not candidate_profile:
            continue

        # Show current user's rating for this candidate, but do not create a
        # Rate record just by opening the waiting room.
        rate = existing_rates.get(candidate_profile.id)
        user.rating = rate.rate if rate else 0
        user.rated = rate is not None

        user.ratings_positive = ratings_positive_map.get(candidate_profile.id, 0)
        user.ratings_neutral = ratings_neutral_map.get(candidate_profile.id, 0)
        user.ratings_negative = ratings_negative_map.get(candidate_profile.id, 0)

        user.email_confirmed = (user.id in verified_user_ids) or bool(candidate_profile.polecajacy)
        user.form_completion_percent = candidate_profile.form_completion_percent
        users_with_ratings.append(user)

    return render(
        request,
        'obywatele/poczekalnia.html',
        {
            'uid': users_with_ratings,  # Users with ratings attached
            'population': population(),
            'acceptance': get_param('acceptance'),
            'delete_inactive_user_after': get_param('delete_inactive_user_after'),
            'required_reputation': required_reputation(),
            'toolbar_views': default_toolbar_views(),
        },
    )


def onboarding_details(request: HttpRequest):
    user = get_onboarding_user_from_request(request)
    if not user:
        error(request, _('Could not find your onboarding account.'))
        return redirect('account_signup')

    profile = user.uzytkownik

    if request.method == 'POST':
        form = OnboardingDetailsForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            user.first_name = form.cleaned_data.get('first_name', '')
            user.last_name = form.cleaned_data.get('last_name', '')
            user.save()

            profile.onboarding_status = Uzytkownik.OnboardingStatus.FORM_COMPLETED
            profile.save()

            success(request, _('Your onboarding form has been saved.'))
            return redirect('obywatele:onboarding_waiting')
    else:
        form = OnboardingDetailsForm(instance=profile, initial={'first_name': user.first_name, 'last_name': user.last_name})

    return render(request, 'obywatele/onboarding_details.html', {'form': form, 'email_confirmed': is_email_confirmed_for_candidate(user, profile)})


def onboarding_waiting(request: HttpRequest):
    user = get_onboarding_user_from_request(request)
    if not user:
        error(request, _('Could not find your onboarding account.'))
        return redirect('account_signup')

    return render(request, 'obywatele/onboarding_waiting.html', {'email_confirmed': is_email_confirmed_for_candidate(user, user.uzytkownik)})


@require_POST
def resend_email_confirmation(request: HttpRequest):
    from allauth.account.internal.flows.email_verification import send_verification_email_at_login
    from allauth.account.stages import EmailVerificationStage, LoginStageController

    stage = LoginStageController.enter(request, EmailVerificationStage.key)
    if not stage or not stage.login.user:
        return redirect('account_login')

    send_verification_email_at_login(request, stage.login)
    return redirect('account_email_verification_sent')


@login_required
def dodaj(request: HttpRequest):
    if request.method == 'POST':
        user_form = UserForm(request.POST)
        profile_form = ProfileForm(request.POST, request.FILES)

        if user_form.is_valid() and profile_form.is_valid():
            mail = user_form.cleaned_data['email']
            if User.objects.filter(email__iexact=mail).exists():
                # is_valid doesn't check if email exist
                message = _('Email already exist')
                error(request, (message))
                return redirect('obywatele:zaproponuj_osobe')

            else:
                # If everything is ok
                candidate = user_form.save()
                candidate.is_active = False
                candidate.save()

                # CANDIDATE — profil powstał już przez sygnał post_save;
                # pola profilu kopiujemy po autorytatywnej liście z modelu.
                candidate_profile = candidate.uzytkownik
                candidate_profile.polecajacy = request.user.username
                for field in (*Uzytkownik.ONBOARDING_FORM_FIELDS, *Uzytkownik.LOCATION_FIELDS):
                    setattr(candidate_profile, field, profile_form.cleaned_data[field])
                candidate_profile.save()

                # Since you proposed new person,
                # you probably also want to accept him/her
                citizen = request.user.uzytkownik
                rate = Rate()
                rate.obywatel = citizen
                rate.kandydat = candidate_profile
                rate.rate = 1
                rate.save()

                # Create EmailAddress with verified=True for manually invited users
                EmailAddress.objects.get_or_create(user=candidate, email=candidate.email, defaults={'verified': True, 'primary': True})

                message = _('The new user has been saved')
                success(request, (message))

                log.info(
                    f'EMAIL_DIAG trigger=new_citizen_proposed source=obywatele.views.dodaj actor_user_id={request.user.id} actor_username={request.user.username} candidate_user_id={candidate.id} candidate_username={candidate.username} subject={_("New citizen has been proposed")}'
                )
                citizen_proposed.send(sender='obywatele.views.dodaj', candidate=candidate, proposed_by=request.user)

                return redirect('obywatele:poczekalnia')
        else:
            error_messages = []

            for form in (user_form, profile_form):
                errors = form.errors.get_json_data()
                for field_errors in errors.values():
                    for err in field_errors:
                        error_messages.append(err.get('message'))

            message = error_messages[0] if error_messages else _('Please correct the highlighted errors.')
            error(request, (message))
    else:
        user_form = UserForm()
        profile_form = ProfileForm()

    return render(request, 'obywatele/dodaj.html', {'user_form': user_form, 'profile_form': profile_form})


@csrf_exempt
@require_http_methods(['GET', 'POST'])
def unsubscribe_notifications(request: HttpRequest, token: str):
    try:
        user = user_from_unsubscribe_token(token)
    except (BadSignature, SignatureExpired, User.DoesNotExist, KeyError, TypeError):
        return HttpResponse(_('This unsubscribe link is invalid or has expired.'), status=400)

    if request.method == 'POST':
        if request.POST.get('List-Unsubscribe') != 'One-Click':
            return HttpResponse(_('Invalid unsubscribe request.'), status=400)
        unsubscribe_user_notifications(user, source='gmail_one_click')
        return render(request, 'obywatele/unsubscribe_notifications.html', {'unsubscribed': True})

    return render(request, 'obywatele/unsubscribe_notifications.html')


@login_required
def my_profile(request: HttpRequest):
    user = request.user
    profile = Uzytkownik.objects.get(pk=request.user.uzytkownik.pk)
    edit_profile = request.method == 'POST' or request.GET.get('edit') == 'details'
    profile_form = None

    if edit_profile:
        profile_form = ProfileForm(
            request.POST if request.method == 'POST' else None, request.FILES if request.method == 'POST' else None, instance=profile, initial={'first_name': user.first_name, 'last_name': user.last_name}
        )
        if request.method == 'POST' and profile_form.is_valid():
            with transaction.atomic():
                user.first_name = profile_form.cleaned_data['first_name']
                user.last_name = profile_form.cleaned_data['last_name']
                user.save(update_fields=['first_name', 'last_name'])
                profile_form.save()
            success(request, _('Changes was saved'))
            return redirect('obywatele:my_profile')

    push_notifications = [
        {'type': 'push_task', 'title': _('Activities'), 'description': _('New activities'), 'enabled': profile.push_notifications_task},
        {'type': 'push_obywatele', 'title': _('Citizenship'), 'description': _('New citizens, membership requests'), 'enabled': profile.push_notifications_obywatele},
        {'type': 'push_post', 'title': _('Documents'), 'description': _('New and updated documents'), 'enabled': profile.push_notifications_post},
        {'type': 'push_events', 'title': _('Calendar'), 'description': _('Upcoming events, reminders'), 'enabled': profile.push_notifications_events},
        {'type': 'push_glosowania', 'title': _('Voting'), 'description': _('Law proposals, voting reminders, results'), 'enabled': profile.push_notifications_glosowania},
        {'type': 'push_survey', 'title': _('Surveys'), 'description': _('New surveys'), 'enabled': profile.push_notifications_survey},
        {'type': 'push_bookkeeping', 'title': _('Resources'), 'description': _('New financial transactions'), 'enabled': profile.push_notifications_bookkeeping},
        {'type': 'push_chat', 'title': _('Chat'), 'description': _('New messages from rooms you haven\'t muted'), 'enabled': profile.push_notifications_chat},
    ]

    push_devices = [
        {'type': 'push_phone', 'title': _('Phone'), 'description': _('Mobile phones and tablets'), 'enabled': profile.push_phone_enabled},
        {'type': 'push_computer', 'title': _('Computer'), 'description': _('Desktop browsers and PWAs'), 'enabled': profile.push_computer_enabled},
    ]

    deletion_request = getattr(user, 'deletion_request', None)

    return render(
        request,
        'obywatele/my_profile.html',
        {
            'profile': profile,
            'user': user,
            'population': population(),
            'required_reputation': required_reputation(),
            'email_frequency': profile.email_frequency,
            'email_frequency_choices': Uzytkownik.EmailFrequency.choices,
            'theme': profile.theme,
            'theme_choices': Uzytkownik.Theme.choices,
            'push_notifications': push_notifications,
            'push_devices': push_devices,
            'avatar_form': AvatarForm(),
            'password_form': PasswordChangeForm(user),
            'email_form': EmailChangeForm(user),
            'username_form': UsernameChangeForm(user),
            'deletion_request': deletion_request,
            'edit_profile': edit_profile,
            'profile_form': profile_form,
        },
    )


@login_required
def upload_avatar(request: HttpRequest):
    profile = request.user.uzytkownik
    if request.method == 'POST':
        form = AvatarForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            success(request, _('Saved.'))
        else:
            message = next(iter(form.errors.get('avatar', [])), _('Please correct the highlighted errors.'))
            error(request, message)
    return redirect('obywatele:my_profile')


@login_required
@require_POST
def toggle_person_push(request: HttpRequest, pk: int):
    target = get_object_or_404(User, pk=pk, is_active=True)
    if target == request.user:
        return JsonResponse({'success': False, 'error': 'Invalid target'}, status=400)

    try:
        enabled = json.loads(request.body).get('enabled', False)
    except (json.JSONDecodeError, AttributeError):
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)

    if not isinstance(enabled, bool):
        return JsonResponse({'success': False, 'error': 'Invalid enabled value'}, status=400)

    muted_users = request.user.uzytkownik.muted_push_users
    if enabled:
        muted_users.remove(target)
    else:
        muted_users.add(target)
    return JsonResponse({'success': True})


@login_required
@require_POST
def toggle_notification(request: HttpRequest):

    PUSH_FIELDS = {
        'push_obywatele': 'push_notifications_obywatele',
        'push_glosowania': 'push_notifications_glosowania',
        'push_events': 'push_notifications_events',
        'push_chat': 'push_notifications_chat',
        'push_post': 'push_notifications_post',
        'push_task': 'push_notifications_task',
        'push_survey': 'push_notifications_survey',
        'push_bookkeeping': 'push_notifications_bookkeeping',
        'push_phone': 'push_phone_enabled',
        'push_computer': 'push_computer_enabled',
    }

    try:
        data = json.loads(request.body)
        notification_type = request.GET.get('type')

        profile = request.user.uzytkownik

        if notification_type == 'email_frequency':
            value = data.get('value')
            if value not in [choice[0] for choice in Uzytkownik.EmailFrequency.choices]:
                return JsonResponse({'success': False, 'error': 'Invalid frequency'})
            profile.email_frequency = value
            if value != Uzytkownik.EmailFrequency.NEVER:
                clear_notifications_unsubscribe(profile)
            profile.save()
            return JsonResponse({'success': True})

        if notification_type == 'theme':
            value = data.get('value')
            if value not in [choice[0] for choice in Uzytkownik.Theme.choices]:
                return JsonResponse({'success': False, 'error': 'Invalid theme'})
            profile.theme = value
            profile.save()
            return JsonResponse({'success': True})

        field_name = PUSH_FIELDS.get(notification_type)
        if not field_name:
            return JsonResponse({'success': False, 'error': 'Invalid notification type'})

        enabled = data.get('enabled', False)
        setattr(profile, field_name, enabled)
        if enabled:
            clear_notifications_unsubscribe(profile)
        profile.save()

        return JsonResponse({'success': True})

    except (json.JSONDecodeError, AttributeError):
        return JsonResponse({'success': False, 'error': 'Invalid request'})


def _legacy_resource_redirect(request, target, kwargs=None):
    url = reverse(target, kwargs=kwargs or {})
    if request.GET:
        url = f'{url}?{request.GET.urlencode()}'
    if request.method in ('GET', 'HEAD'):
        return redirect(url)
    response = HttpResponse(status=307)
    response['Location'] = url
    return response


@login_required
@require_http_methods(['GET'])
def my_assets(request: HttpRequest):
    return _legacy_resource_redirect(request, 'bookkeeping:resource_list')


@login_required
@require_POST
def save_resource_assignment(request: HttpRequest):
    return _legacy_resource_redirect(request, 'bookkeeping:resource_create')


@login_required
def edit_resource_assignment(request: HttpRequest, pk: int):
    return _legacy_resource_redirect(request, 'bookkeeping:resource_update', {'pk': pk})


@login_required
@require_POST
def delete_resource_assignment(request: HttpRequest, pk: int):
    return _legacy_resource_redirect(request, 'bookkeeping:resource_delete', {'pk': pk})


@login_required
def search_resource_items(request: HttpRequest):
    return _legacy_resource_redirect(request, 'bookkeeping:resource_search')


@login_required
def legacy_resource_catalog(request: HttpRequest):
    return _legacy_resource_redirect(request, 'bookkeeping:resource_list')


@login_required
@require_POST
def private_note(request: HttpRequest, pk: int):
    subject = get_object_or_404(Uzytkownik, uid_id=pk)
    author = request.user.uzytkownik
    if subject == author:
        return JsonResponse({'error': _('You cannot create a note about yourself.')}, status=400)

    content = request.POST.get('content', '')
    content = '\n'.join(line.strip() for line in content.splitlines()).strip()
    if len(content) > 500:
        return JsonResponse({'error': _('The note cannot exceed 500 characters.')}, status=400)

    if content:
        PrivateNote.objects.update_or_create(author=author, subject=subject, defaults={'content': content})
    else:
        PrivateNote.objects.filter(author=author, subject=subject).delete()

    return redirect(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': pk}))


@login_required
def obywatele_szczegoly(request: HttpRequest, pk: int):
    '''
    -[x] There has to be a table relating user and new person. This table is needed because vote for person may be withdrawn at some point. So there are 3 states:
      1. Candidate is positive
      2. Candidate is neutral (not clicked, default)
      3. Candidate is negative
    3 states are needed because:
      - this is a fact, those 3 states really exist
      - but most importantly: it should be possible to take reputation away - even if somebody did not give reputation to that person before.
    -[x] Reputation should be calculated from Rate table relating citizen and candidate.
    -[x] Counter should NOT be zeroed out if person drop below required reputation.
    -[x] New person increase population so also increase reputation requirements for existing citizens. Therefore every time new person is accepted - every other old member should have his reputation increased autmatically. And vice versa - if somebody is banned - everyone else should loose one point of reputation from banned person.
    '''
    # zliczaj_obywateli(request)  # run reputation counting because a lot can change in the meanwhile

    candidate_profile = get_object_or_404(Uzytkownik.objects, uid_id=pk)
    candidate_user = User.objects.get(pk=pk)
    email_confirmed = is_email_confirmed_for_candidate(candidate_user, candidate_profile)
    form_completion_percent = candidate_profile.form_completion_percent
    citizen_profile = request.user.uzytkownik
    polecajacy = citizen_profile.polecajacy

    # Do not auto-create a Rate record on GET; only create one when the citizen
    # explicitly casts a vote. This keeps the neutral rating counter accurate.
    rate = Rate.objects.filter(kandydat=candidate_profile, obywatel=citizen_profile).first()

    if request.method == 'POST' and candidate_profile != citizen_profile:
        action = request.POST.get('action')
        if action == 'accept':
            if rate is None:
                rate = Rate.objects.create(kandydat=candidate_profile, obywatel=citizen_profile, rate=1)
            else:
                rate.rate = 1
                rate.save(update_fields=['rate'])
        elif action == 'reject':
            if rate is None:
                rate = Rate.objects.create(kandydat=candidate_profile, obywatel=citizen_profile, rate=-1)
            else:
                rate.rate = -1
                rate.save(update_fields=['rate'])
        elif action == 'reset':
            if rate is None:
                rate = Rate.objects.create(kandydat=candidate_profile, obywatel=citizen_profile, rate=0)
            else:
                rate.rate = 0
                rate.save(update_fields=['rate'])
        return redirect(request.path)

    if rate is None:
        r1 = 'unrated'
    elif rate.rate == 0:
        r1 = 'neutral'
    elif rate.rate == 1:
        r1 = 'positive'
    else:
        r1 = 'negative'

    ratings_positive = Rate.objects.filter(kandydat=candidate_profile, rate=1).count()
    ratings_neutral = Rate.objects.filter(kandydat=candidate_profile, rate=0).count()
    ratings_negative = Rate.objects.filter(kandydat=candidate_profile, rate=-1).count()

    # Previous and Next
    obj = get_object_or_404(User, pk=pk)
    # Przewijaj w tej samej kolejności co lista obywateli, honorując parametr
    # 'sort' (przekazywany z listy), zachowując filtr po is_active.
    allowed_sort_fields = {
        'username': 'username',
        'email': 'email',
        'phone': 'uzytkownik__phone',
        'last_login': 'last_login',
        'city': 'uzytkownik__city',
        'first_name': 'first_name',
        'last_name': 'last_name',
        'joined': 'uzytkownik__data_przyjecia',
    }
    blank_annotations = {
        'username': Q(username__isnull=True) | Q(username__exact=''),
        'email': Q(email__isnull=True) | Q(email__exact=''),
        'phone': Q(uzytkownik__phone__isnull=True) | Q(uzytkownik__phone__exact=''),
        'last_login': Q(last_login__isnull=True),
        'city': Q(uzytkownik__city__isnull=True) | Q(uzytkownik__city__exact=''),
        'first_name': Q(first_name__isnull=True) | Q(first_name__exact=''),
        'last_name': Q(last_name__isnull=True) | Q(last_name__exact=''),
        'joined': Q(uzytkownik__data_przyjecia__isnull=True),
    }
    default_sort = '-joined'
    requested_sort = request.GET.get('sort', default_sort)
    requested_field = requested_sort.lstrip('-')
    if requested_field not in allowed_sort_fields:
        requested_sort = default_sort
        requested_field = default_sort.lstrip('-')

    order_prefix = '-' if requested_sort.startswith('-') else ''
    ordered_qs = (
        User.objects.filter(is_active=obj.is_active)
        .annotate(sort_is_blank=Case(When(blank_annotations[requested_field], then=Value(1)), default=Value(0), output_field=IntegerField()))
        .order_by('sort_is_blank', f'{order_prefix}{allowed_sort_fields[requested_field]}', 'id')
    )
    ordered_pks = list(ordered_qs.values_list('pk', flat=True))
    try:
        idx = ordered_pks.index(obj.pk)
    except ValueError:
        idx = -1

    # 'next' => przycisk "← Previous" (w górę listy, do poprzedniego)
    # 'prev' => przycisk "Next →" (w dół listy, do następnego)
    # Pierwsza osoba na liście (idx == 0) => brak "Previous", dostępny "Next".
    next = User.objects.filter(pk=ordered_pks[idx - 1]).first() if idx > 0 else None
    prev = User.objects.filter(pk=ordered_pks[idx + 1]).first() if 0 <= idx < len(ordered_pks) - 1 else None
    sort_param = f'sort={requested_sort}' if requested_sort != default_sort else ''

    candidate_deletion_request = getattr(candidate_user, 'deletion_request', None)
    person_push_enabled = candidate_user != request.user and not citizen_profile.muted_push_users.filter(pk=candidate_user.pk).exists()
    person_private_note = None if candidate_profile == citizen_profile else PrivateNote.objects.filter(author=citizen_profile, subject=candidate_profile).first()
    dm_room = None
    if obj.is_active and candidate_user != request.user:
        dm_room = Room.get_or_create_for_users(request.user, candidate_user)
        if dm_room.archived:
            dm_room.archived = False
            dm_room.save(update_fields=['archived'])
    dm_unread_counts = ChatRoomRepository(request.user).get_unread_message_counts_for_rooms_sync([dm_room.pk] if dm_room else [])
    dm_unread_count = dm_unread_counts.get(dm_room.pk, 0) if dm_room else 0

    return render(
        request,
        'obywatele/szczegoly.html',
        {
            'b': candidate_profile,
            'd': citizen_profile,
            'wr': required_reputation(),
            'rate': r1,
            'p': polecajacy,
            'prev': prev,
            'next': next,
            'active': obj.is_active,
            'email_confirmed': email_confirmed,
            'form_completion_percent': form_completion_percent,
            'ratings_positive': ratings_positive,
            'ratings_neutral': ratings_neutral,
            'ratings_negative': ratings_negative,
            'candidate_deletion_request': candidate_deletion_request,
            'person_push_enabled': person_push_enabled,
            'person_private_note': person_private_note,
            'private_note_max_length': PrivateNote._meta.get_field('content').max_length,
            'private_note_url': reverse('obywatele:private_note', kwargs={'pk': pk}),
            'dm_room': dm_room if obj.is_active else None,
            'dm_unread_count': dm_unread_count,
            'sort_param': sort_param,
            'MESSAGE_MAX_LENGTH': s.MESSAGE_MAX_LENGTH,
            'ec_translations': get_chat_translations(),
        },
    )


@login_required
def candidate_edit(request: HttpRequest, pk: int):
    candidate_user = get_object_or_404(User, pk=pk, is_active=False)
    candidate_profile = get_object_or_404(Uzytkownik, uid=candidate_user)

    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=candidate_profile)
        if form.is_valid():
            candidate_user.first_name = form.cleaned_data.get('first_name') or candidate_user.first_name
            candidate_user.last_name = form.cleaned_data.get('last_name') or candidate_user.last_name
            candidate_user.save(update_fields=['first_name', 'last_name'])
            form.save()
            success(request, _('Candidate profile has been updated.'))
            return redirect('obywatele:poczekalnia_szczegoly', pk=pk)
        else:
            error(request, _('Please correct the highlighted errors.'))
    else:
        form = ProfileForm(instance=candidate_profile, initial={'first_name': candidate_user.first_name, 'last_name': candidate_user.last_name})

    return render(request, 'obywatele/candidate_edit.html', {'form': form, 'candidate_user': candidate_user, 'candidate_profile': candidate_profile})


@receiver(user_signed_up)
def DeactivateNewUser(sender, **kwargs):
    user = kwargs.get('user')
    if not user:
        log.error('Missing user in DeactivateNewUser signal')
        return

    if user.is_active:
        user.is_active = False
        user.save(update_fields=['is_active'])
        invalidate_user_sessions(user)


@receiver(email_confirmed)
def set_onboarding_email_confirmed(sender, request, email_address, **kwargs):
    user = email_address.user
    profile = user.uzytkownik
    messages.success(request, _('You have confirmed %(email)s.') % {'email': email_address.email})

    if profile.onboarding_status == Uzytkownik.OnboardingStatus.EMAIL_ENTERED:
        profile.onboarding_status = Uzytkownik.OnboardingStatus.EMAIL_CONFIRMED
        profile.save()

        # Send onboarding email with link to form
        onboarding_token = signer.sign(str(user.id))
        query_params = urlencode({'token': onboarding_token})
        onboarding_url = request.build_absolute_uri(reverse('obywatele:onboarding_details') + f'?{query_params}')

        with override(get_user_language(user)):
            subject = _('Fill out your onboarding form')
            body = _('Your email has been confirmed.\n\nPlease fill out your onboarding form here: %(link)s') % {'link': onboarding_url}
            send_mail(subject, body, s.DEFAULT_FROM_EMAIL, [email_address.email], fail_silently=False)


@require_POST
def set_user_language(request: HttpRequest):
    """Set the interface language.

    Open to anonymous users so the language can be chosen on the landing page and
    kept through the whole signup/onboarding flow (which runs unauthenticated).
    Persistence relies on the django_language cookie, read by LocaleMiddleware on
    every request. For authenticated users we additionally store the choice in
    their profile so it survives a cookie reset.
    """
    lang = request.POST.get('language', '').strip()
    next_url = request.POST.get('next', '/')
    # Endpoint is reachable by anonymous users, so guard against open redirects.
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = '/'

    # Only authenticated users have a profile to persist the choice to.
    profile = request.user.uzytkownik if request.user.is_authenticated else None

    if lang and check_for_language(lang):
        if profile:
            profile.language = lang
            profile.save(update_fields=['language'])
        translation.activate(lang)
        response = redirect(next_url)
        response.set_cookie(
            s.LANGUAGE_COOKIE_NAME,
            lang,
            max_age=s.LANGUAGE_COOKIE_AGE,
            path=s.LANGUAGE_COOKIE_PATH,
            domain=s.LANGUAGE_COOKIE_DOMAIN,
            secure=s.LANGUAGE_COOKIE_SECURE,
            httponly=s.LANGUAGE_COOKIE_HTTPONLY,
            samesite=s.LANGUAGE_COOKIE_SAMESITE,
        )
    elif lang == '':
        # Reset to auto-detect
        if profile:
            profile.language = ''
            profile.save(update_fields=['language'])
        response = redirect(next_url)
        response.delete_cookie(s.LANGUAGE_COOKIE_NAME, path=s.LANGUAGE_COOKIE_PATH)
    else:
        response = redirect(next_url)

    return response


@login_required
def citizen_czaty(request: HttpRequest, pk: int):
    target_user = get_object_or_404(User, pk=pk)
    rows = get_user_public_message_rows(target_user, request.user)
    template = 'obywatele/_citizen_czaty_partial.html' if request.headers.get('X-Requested-With') == 'XMLHttpRequest' else 'obywatele/citizen_czaty.html'
    return render(request, template, {'target_user': target_user, 'rows': rows, 'is_own': request.user.pk == pk})


@login_required
def citizen_zadania(request: HttpRequest, pk: int):
    target_user = get_object_or_404(User, pk=pk)
    tasks = get_user_tasks(target_user)
    template = 'obywatele/_citizen_zadania_partial.html' if request.headers.get('X-Requested-With') == 'XMLHttpRequest' else 'obywatele/citizen_zadania.html'
    return render(request, template, {'target_user': target_user, 'tasks': tasks, 'is_own': request.user.pk == pk})


@login_required
def citizen_aktywnosc(request: HttpRequest, pk: int):
    target_user = get_object_or_404(User, pk=pk)
    target_profile = get_object_or_404(Uzytkownik, uid=target_user)
    items = get_citizen_activity(target_user, target_profile)
    template = 'obywatele/_citizen_aktywnosc_partial.html' if request.headers.get('X-Requested-With') == 'XMLHttpRequest' else 'obywatele/citizen_aktywnosc.html'
    return render(request, template, {'target_user': target_user, 'items': items, 'is_own': request.user.pk == pk})


@login_required
def citizen_zalozono(request: HttpRequest, pk: int):
    target_user = get_object_or_404(User, pk=pk)
    items = get_citizen_created_items(target_user)
    template = 'obywatele/_citizen_zalozono_partial.html' if request.headers.get('X-Requested-With') == 'XMLHttpRequest' else 'obywatele/citizen_zalozono.html'
    return render(request, template, {'target_user': target_user, 'items': items, 'is_own': request.user.pk == pk})


@login_required
@require_POST
def request_deletion(request: HttpRequest):
    user = request.user
    if hasattr(user, 'deletion_request'):
        error(request, _('A deletion request already exists for your account.'))
        return redirect('obywatele:my_profile')

    reason = request.POST.get('reason', '').strip()
    publish_after_deletion = request.POST.get('publication_timing') == 'after_deletion'
    publish_anonymously = request.POST.get('publication_identity', 'anonymous') != 'named'
    if reason and not publish_after_deletion:
        publish_deletion_feedback(reason, anonymous=publish_anonymously, author_name=user.get_full_name() or user.username)

    scheduled = timezone.now() + timedelta(days=30)
    DeletionRequest.objects.create(user=user, scheduled_for=scheduled, reason=reason if publish_after_deletion else '', publish_after_deletion=publish_after_deletion, publish_anonymously=publish_anonymously)
    CitizenActivity.objects.create(uzytkownik=user.uzytkownik, activity_type=CitizenActivity.ActivityType.DELETION_REQUESTED)
    log.info(f'User {user.username} (id={user.id}) requested account deletion, scheduled for {scheduled.date()}')
    success(request, _('Your account deletion has been scheduled. Your data will be permanently removed in 30 days. You can cancel this request at any time before then.'))
    return redirect('obywatele:my_profile')


@login_required
@require_POST
def cancel_deletion(request: HttpRequest):
    user = request.user
    try:
        dr = user.deletion_request
        dr.delete()
        log.info(f'User {user.username} (id={user.id}) cancelled their account deletion request')
        success(request, _('Your account deletion request has been cancelled.'))
    except DeletionRequest.DoesNotExist:
        error(request, _('No active deletion request found.'))
    return redirect('obywatele:my_profile')
