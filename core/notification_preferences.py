"""Generic recipient preference interface used by notification delivery."""

from core.services.notifications import get_notification_preference_provider

NOTIFICATION_CATEGORIES = frozenset({'obywatele', 'glosowania', 'chat', 'events', 'post', 'task', 'survey', 'bookkeeping'})


def _push_enabled_for_user(user, notification_type):
    return get_notification_preference_provider().push_enabled_for_user(user, notification_type)


def _push_muted_for_source(user, source_user_id):
    return get_notification_preference_provider().push_muted_for_source(user, source_user_id)


def _push_user_ids(notification_type):
    return get_notification_preference_provider().push_user_ids(notification_type)


def _filter_push_devices_for_user(user, devices):
    return get_notification_preference_provider().filter_push_devices_for_user(user, devices)


def _filter_push_devices(devices):
    return get_notification_preference_provider().filter_push_devices(devices)


def _filter_notifiable_users(users):
    return get_notification_preference_provider().filter_notifiable_users(users)
