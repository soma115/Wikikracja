"""Generic notification preference provider contract and unsubscribe helpers."""

from django.core import signing

from core.utils import build_site_url

UNSUBSCRIBE_SALT = 'notifications.unsubscribe'
UNSUBSCRIBE_MAX_AGE = 60 * 60 * 24 * 365 * 5

_PROVIDER_METHODS = (
    'notifications_unsubscribed',
    'unsubscribe_user_notifications',
    'clear_notifications_unsubscribe',
    'push_enabled_for_user',
    'push_muted_for_source',
    'push_user_ids',
    'filter_push_devices_for_user',
    'filter_push_devices',
    'filter_notifiable_users',
)
_provider = None


def register_notification_preference_provider(provider) -> None:
    """Register the profile-backed implementation of notification preferences."""
    missing = [name for name in _PROVIDER_METHODS if not callable(getattr(provider, name, None))]
    if missing:
        raise TypeError(f'Notification preference provider is missing methods: {", ".join(missing)}')
    global _provider
    _provider = provider


def get_notification_preference_provider():
    """Return the registered preference provider or fail during application startup."""
    if _provider is None:
        raise RuntimeError('Notification preference provider is not registered')
    return _provider


def notifications_unsubscribed(user) -> bool:
    return get_notification_preference_provider().notifications_unsubscribed(user)


def unsubscribe_user_notifications(user, *, source: str) -> None:
    get_notification_preference_provider().unsubscribe_user_notifications(user, source=source)


def clear_notifications_unsubscribe(profile) -> None:
    get_notification_preference_provider().clear_notifications_unsubscribe(profile)


def make_unsubscribe_token(user) -> str:
    return signing.dumps({'user_id': user.pk, 'purpose': 'all-notifications'}, salt=UNSUBSCRIBE_SALT)


def user_from_unsubscribe_token(token):
    from django.contrib.auth import get_user_model

    payload = signing.loads(token, salt=UNSUBSCRIBE_SALT, max_age=UNSUBSCRIBE_MAX_AGE)
    if payload.get('purpose') != 'all-notifications':
        raise signing.BadSignature('Invalid unsubscribe purpose')
    return get_user_model().objects.get(pk=payload['user_id'])


def build_unsubscribe_url(user) -> str:
    return build_site_url(f'/email/unsubscribe/{make_unsubscribe_token(user)}/')


def unsubscribe_headers(user) -> dict[str, str]:
    url = build_unsubscribe_url(user)
    return {'List-Unsubscribe': f'<{url}>', 'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click'}
