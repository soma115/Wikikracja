from unittest.mock import patch

import pytest

from core import dashboard_registry, feed_registry, search_registry
from core.services.feed import make_read_status_markers


def get_items(_since):
    return []


def get_context(_user, _month_param):
    return {'widget': True}


def search_items(_query, _active_categories, _user, _limit):
    return []


def test_feed_provider_registration_is_idempotent_and_rejects_conflicts():
    with patch.object(feed_registry, '_providers', {}):
        feed_registry.register_feed_provider('test', get_items=get_items)
        feed_registry.register_feed_provider('test', get_items=get_items)

        assert feed_registry.get_provider('test').get_items is get_items

        with pytest.raises(ValueError, match='test'):
            feed_registry.register_feed_provider('test', get_items=lambda _since: [])


def test_dashboard_provider_registration_is_idempotent_and_rejects_conflicts():
    with patch.object(dashboard_registry, '_providers', {}):
        dashboard_registry.register_dashboard_provider('test', get_context=get_context)
        dashboard_registry.register_dashboard_provider('test', get_context=get_context)

        assert dashboard_registry.collect_dashboard_context(None) == {'widget': True}

        with pytest.raises(ValueError, match='test'):
            dashboard_registry.register_dashboard_provider('test', get_public_context=lambda: {})


def test_search_provider_registration_is_idempotent_and_rejects_conflicts():
    with patch.object(search_registry, '_providers', []):
        search_registry.register_search_provider('test', search=search_items)
        search_registry.register_search_provider('test', search=search_items)

        assert search_registry.collect_search_results('query', {'test'}, None) == []
        assert len(search_registry._providers) == 1

        with pytest.raises(ValueError, match='test'):
            search_registry.register_search_provider('test', search=lambda *_args: [])


def test_feed_read_markers_are_stable_for_repeated_app_initialization():
    first = make_read_status_markers('test')
    second = make_read_status_markers('test')

    assert first is second
