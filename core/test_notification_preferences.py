from types import SimpleNamespace

import pytest

import obywatele.notification_preferences as profile_provider
from core import notification_preferences
from core.services import notifications as service


def test_profile_notification_preference_provider_is_registered_at_startup():
    assert service.get_notification_preference_provider() is profile_provider


def test_profile_preference_fields_cover_all_notification_categories():
    assert set(profile_provider.PUSH_PREFERENCE_FIELDS) == set(notification_preferences.NOTIFICATION_CATEGORIES)


def test_missing_notification_preference_provider_fails_fast(monkeypatch):
    monkeypatch.setattr(service, '_provider', None)

    with pytest.raises(RuntimeError, match='not registered'):
        service.get_notification_preference_provider()


def test_notification_preference_provider_requires_the_full_contract(monkeypatch):
    monkeypatch.setattr(service, '_provider', None)

    with pytest.raises(TypeError, match='missing methods'):
        service.register_notification_preference_provider(SimpleNamespace())


def test_notification_preference_interface_delegates_to_registered_provider(monkeypatch):
    user = object()
    devices = object()
    users = object()
    provider = SimpleNamespace(
        notifications_unsubscribed=lambda value: value is user,
        unsubscribe_user_notifications=lambda value, *, source: None,
        clear_notifications_unsubscribe=lambda profile: None,
        push_enabled_for_user=lambda value, category: (value is user, category),
        push_muted_for_source=lambda value, source_user_id: (value is user, source_user_id),
        push_user_ids=lambda category: {category: 1},
        filter_push_devices_for_user=lambda value, queryset: (value is user, queryset is devices),
        filter_push_devices=lambda queryset: queryset is devices,
        filter_notifiable_users=lambda queryset: queryset is users,
    )
    monkeypatch.setattr(service, '_provider', provider)

    assert service.notifications_unsubscribed(user) is True
    assert notification_preferences._push_enabled_for_user(user, 'events') == (True, 'events')
    assert notification_preferences._push_muted_for_source(user, 41) == (True, 41)
    assert notification_preferences._push_user_ids('events') == {'events': 1}
    assert notification_preferences._filter_push_devices_for_user(user, devices) == (True, True)
    assert notification_preferences._filter_push_devices(devices) is True
    assert notification_preferences._filter_notifiable_users(users) is True
