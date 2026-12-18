from urllib.parse import urlencode

import django.contrib.messages as messages
from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed, user_signed_up
from django.conf import settings as s
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.messages import error, success
from django.core.mail import send_mail
from django.core.signing import BadSignature, SignatureExpired
from django.db.models import Count, F
from django.dispatch import receiver
from django.http import HttpRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.utils.translation import override
from django.views.decorators.http import require_POST

from core.utils import default_toolbar_views, get_user_language
from obywatele.forms import OnboardingDetailsForm
from obywatele.models import Rate, Uzytkownik
from obywatele.services import invalidate_user_sessions
from site_settings.params import get_param

from .common import log, population, required_reputation, signer


def waiting_room_users_queryset():
    """Return waiting-room users in the same order in which the list renders them."""
    return User.objects.filter(is_active=False).order_by('-date_joined', '-pk')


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


@login_required
def poczekalnia(request: HttpRequest):
    # zliczaj_obywateli(request)
    uid = waiting_room_users_queryset().select_related('uzytkownik', 'uzytkownik__voivodeship')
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
