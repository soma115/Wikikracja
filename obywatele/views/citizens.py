from datetime import timedelta

from allauth.account.models import EmailAddress
from django.conf import settings as s
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib.messages import error, success
from django.db.models import Case, IntegerField, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from chat.models import Room
from chat.room_repository import ChatRoomRepository
from core.signals import citizen_proposed
from core.utils import default_toolbar_views
from obywatele.forms import ProfileForm, UserForm
from obywatele.map_data import build_map_payload, get_map_location_records
from obywatele.map_geocoding import geocode_location, get_cached_coordinates
from obywatele.models import PrivateNote, Rate, Uzytkownik
from site_settings.params import get_param
from tasks.activity import get_active_coordinated_tasks_by_user_ids

from .audio import citizens_audio_presence_key
from .common import log, population, required_reputation
from .onboarding import is_email_confirmed_for_candidate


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


@login_required
def obywatele(request: HttpRequest):
    city_expression = Coalesce('uzytkownik__locality__name', 'uzytkownik__city_legacy')
    allowed_sort_fields = {
        'username': 'username',
        'email': 'email',
        'phone': 'uzytkownik__phone',
        'last_login': 'last_login',
        'city': city_expression,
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
    if isinstance(sort_expression, str):
        order_by_fields.append(f'{order_prefix}{sort_expression}')
    else:
        order_by_fields.append(sort_expression.desc() if order_prefix else sort_expression.asc())
    order_by_fields.append('id')

    uid = (
        User.objects.filter(is_active=True)
        .select_related('uzytkownik', 'uzytkownik__voivodeship')
        .annotate(
            username_is_blank=Case(When(Q(username__isnull=True) | Q(username__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            email_is_blank=Case(When(Q(email__isnull=True) | Q(email__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            phone_is_blank=Case(When(Q(uzytkownik__phone__isnull=True) | Q(uzytkownik__phone__exact=''), then=Value(1)), default=Value(0), output_field=IntegerField()),
            last_login_is_blank=Case(When(last_login__isnull=True, then=Value(1)), default=Value(0), output_field=IntegerField()),
            city_is_blank=Case(
                When(Q(uzytkownik__locality__isnull=True) & (Q(uzytkownik__city_legacy__isnull=True) | Q(uzytkownik__city_legacy__exact='')), then=Value(1)), default=Value(0), output_field=IntegerField()
            ),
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
                    f'EMAIL_DIAG trigger=new_citizen_proposed source=obywatele.views.citizens.dodaj actor_user_id={request.user.id} actor_username={request.user.username} candidate_user_id={candidate.id} candidate_username={candidate.username} subject={_("New citizen has been proposed")}'
                )
                citizen_proposed.send(sender='obywatele.views.citizens.dodaj', candidate=candidate, proposed_by=request.user)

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
        'city': 'city_display_key',
        'first_name': 'first_name',
        'last_name': 'last_name',
        'joined': 'uzytkownik__data_przyjecia',
    }
    blank_annotations = {
        'username': Q(username__isnull=True) | Q(username__exact=''),
        'email': Q(email__isnull=True) | Q(email__exact=''),
        'phone': Q(uzytkownik__phone__isnull=True) | Q(uzytkownik__phone__exact=''),
        'last_login': Q(last_login__isnull=True),
        'city': Q(uzytkownik__locality__isnull=True) & (Q(uzytkownik__city_legacy__isnull=True) | Q(uzytkownik__city_legacy__exact='')),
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
        .annotate(city_display_key=Coalesce('uzytkownik__locality__name', 'uzytkownik__city_legacy'))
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
        dm_room = Room.find_with_users(request.user, candidate_user)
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
            'dm_unread_count': dm_unread_count,
            'sort_param': sort_param,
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
