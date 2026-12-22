"""Recipient preference lookup for notification delivery."""

import logging

from django.contrib.auth import get_user_model
from django.db.utils import DatabaseError

from core.notification_payloads import NOTIF_LOG_TAG
from core.services.notifications import notifications_unsubscribed

log = logging.getLogger(__name__)


# Maps a notification category to the profile push preference field.
_PUSH_FIELDS = {
    'obywatele': 'push_notifications_obywatele',
    'glosowania': 'push_notifications_glosowania',
    'chat': 'push_notifications_chat',
    'events': 'push_notifications_events',
    'post': 'push_notifications_post',
    'task': 'push_notifications_task',
    'survey': 'push_notifications_survey',
    'bookkeeping': 'push_notifications_bookkeeping',
}


def _push_enabled_for_user(user, notification_type):
    """Return True if the user has not disabled push for the given category."""
    if notifications_unsubscribed(user):
        return False
    if not notification_type:
        return True
    field = _PUSH_FIELDS.get(notification_type)
    if not field:
        return True
    try:
        return getattr(user.uzytkownik, field, True)
    except Exception:
        return True


def _push_muted_for_source(user, source_user_id):
    """Return whether the recipient muted the chat message author."""
    if not source_user_id:
        return False
    try:
        return user.uzytkownik.muted_push_users.filter(pk=source_user_id).exists()
    except Exception:
        return False


def _push_user_ids(notification_type):
    """Return active user IDs that have push enabled for the given category."""
    if not notification_type:
        return None
    field = _PUSH_FIELDS.get(notification_type)
    if not field:
        return None
    User = get_user_model()
    try:
        return set(User.objects.filter(is_active=True, uzytkownik__notifications_unsubscribed_at__isnull=True, **{f'uzytkownik__{field}': True}).values_list('id', flat=True))
    except DatabaseError as e:
        log.warning(f'{NOTIF_LOG_TAG} Failed to load push recipients for {notification_type}: {e}')
        return set()
