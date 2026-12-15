import json
from datetime import timedelta

from django.conf import settings as s
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.contrib.messages import error, success
from django.core.signing import BadSignature, SignatureExpired
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import check_for_language
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from core.services.notifications import clear_notifications_unsubscribe, unsubscribe_user_notifications, user_from_unsubscribe_token
from obywatele.forms import AvatarForm, EmailChangeForm, ProfileForm, UsernameChangeForm
from obywatele.models import CitizenActivity, DeletionRequest, PrivateNote, Uzytkownik
from obywatele.services import publish_deletion_feedback

from .common import log, population, required_reputation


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
