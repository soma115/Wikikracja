"""Notification channel policy and throttling rules."""

import logging

from django.conf import settings
from django.core.cache import cache

from core.notification_payloads import NOTIF_LOG_TAG
from core.notification_preferences import NOTIFICATION_CATEGORIES
from core.utils import get_site_domain

log = logging.getLogger(__name__)


def get_push_event_config(event_key):
    """Return a validated event policy or None so unknown events fail closed."""
    events = getattr(settings, 'PUSH_EVENTS', {})
    config = events.get(event_key) if isinstance(events, dict) else None
    if not isinstance(config, dict) or config.get('module') not in NOTIFICATION_CATEGORIES or any(type(config.get(channel)) is not bool for channel in ('fcm', 'websocket')):
        log.error('%s Unknown or invalid PUSH event configuration: %s', NOTIF_LOG_TAG, event_key)
        return None
    return config


def _claim_post_update_notification(post_id):
    """Claim the 90-minute notification window for a post update."""
    try:
        instance = get_site_domain()
        key = f'notification-throttle:{instance}:post:{post_id}:updated'
        claimed = cache.add(key, True, timeout=settings.NOTIFICATION_THROTTLE_SECONDS)
    except Exception as error:
        log.warning(f'{NOTIF_LOG_TAG} Post update throttling unavailable; sending notification: {error}')
        return True

    if not claimed:
        log.debug(f'{NOTIF_LOG_TAG} Skipping repeated post update notification for post {post_id}')
    return claimed
