"""Uzytkownik-backed implementation of notification preferences."""

import logging

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.db.utils import DatabaseError
from django.utils import timezone

from core.notification_payloads import NOTIF_LOG_TAG
from obywatele.models import Uzytkownik

log = logging.getLogger(__name__)

# Maps a notification category to the profile push preference field.
PUSH_PREFERENCE_FIELDS = {
    'obywatele': 'push_notifications_obywatele',
    'glosowania': 'push_notifications_glosowania',
    'chat': 'push_notifications_chat',
    'events': 'push_notifications_events',
    'post': 'push_notifications_post',
    'task': 'push_notifications_task',
    'survey': 'push_notifications_survey',
    'bookkeeping': 'push_notifications_bookkeeping',
}


def unsubscribe_user_notifications(user, *, source: str) -> None:
    """Disable all subscription notifications for a user, safely and idempotently."""
    profile = user.uzytkownik
    update_fields = [
        'email_frequency',
        'notifications_unsubscribed_at',
        'notifications_unsubscribe_source',
        'push_phone_enabled',
        'push_computer_enabled',
        'push_notifications_obywatele',
        'push_notifications_glosowania',
        'push_notifications_chat',
        'push_notifications_events',
        'push_notifications_post',
        'push_notifications_task',
        'push_notifications_survey',
    ]
    with transaction.atomic():
        profile.email_frequency = Uzytkownik.EmailFrequency.NEVER
        profile.notifications_unsubscribed_at = profile.notifications_unsubscribed_at or timezone.now()
        profile.notifications_unsubscribe_source = source
        profile.push_phone_enabled = False
        profile.push_computer_enabled = False
        for field in update_fields[5:]:
            setattr(profile, field, False)
        profile.save(update_fields=update_fields)


def notifications_unsubscribed(user) -> bool:
    try:
        return user.uzytkownik.notifications_unsubscribed_at is not None
    except (AttributeError, Uzytkownik.DoesNotExist):
        return False


def clear_notifications_unsubscribe(profile) -> None:
    if profile.notifications_unsubscribed_at is not None:
        profile.notifications_unsubscribed_at = None
        profile.notifications_unsubscribe_source = ''
        profile.save(update_fields=['notifications_unsubscribed_at', 'notifications_unsubscribe_source'])


def push_enabled_for_user(user, notification_type):
    """Return True if the user has not disabled push for the given category."""
    if notifications_unsubscribed(user):
        return False
    if not notification_type:
        return True
    field = PUSH_PREFERENCE_FIELDS.get(notification_type)
    if not field:
        return True
    try:
        return getattr(user.uzytkownik, field, True)
    except Exception:
        return True


def push_muted_for_source(user, source_user_id):
    """Return whether the recipient muted the chat message author."""
    if not source_user_id:
        return False
    try:
        return user.uzytkownik.muted_push_users.filter(pk=source_user_id).exists()
    except Exception:
        return False


def push_user_ids(notification_type):
    """Return active user IDs that have push enabled for the given category."""
    if not notification_type:
        return None
    field = PUSH_PREFERENCE_FIELDS.get(notification_type)
    if not field:
        return None
    User = get_user_model()
    try:
        return set(User.objects.filter(is_active=True, uzytkownik__notifications_unsubscribed_at__isnull=True, **{f'uzytkownik__{field}': True}).values_list('id', flat=True))
    except DatabaseError as e:
        log.warning(f'{NOTIF_LOG_TAG} Failed to load push recipients for {notification_type}: {e}')
        return set()


def filter_push_devices_for_user(user, devices):
    """Apply the profile's device-type preferences for a single recipient."""
    try:
        profile = user.uzytkownik
    except Exception:
        return devices
    if not profile.push_phone_enabled:
        devices = devices.exclude(name__in=('mobile', 'tablet'))
    if not profile.push_computer_enabled:
        devices = devices.exclude(name='desktop')
    return devices


def filter_push_devices(devices):
    """Apply subscription and per-device profile preferences to a device queryset."""
    return devices.filter(user__uzytkownik__notifications_unsubscribed_at__isnull=True).exclude(
        Q(name__in=('mobile', 'tablet'), user__uzytkownik__push_phone_enabled=False) | Q(name='desktop', user__uzytkownik__push_computer_enabled=False)
    )


def filter_notifiable_users(users):
    """Exclude users who globally unsubscribed from notifications."""
    return users.filter(uzytkownik__notifications_unsubscribed_at__isnull=True)
