from django.apps import AppConfig


class ObywateleConfig(AppConfig):
    name = 'obywatele'

    def ready(self):
        from django.db.models.signals import post_delete, post_save

        import obywatele.signals  # noqa: F401
        from core.dashboard_registry import register_dashboard_provider
        from core.feed_registry import register_feed_provider
        from core.models import ReadStatus
        from core.realtime_state_registry import register_realtime_group_provider
        from core.search_registry import register_search_provider
        from core.services.feed import invalidate_feed_cache_on_change, make_read_status_markers
        from core.services.notifications import register_notification_preference_provider

        from . import notification_preferences
        from .dashboard import get_context as get_dashboard_context
        from .feed import get_feed_items
        from .models import CitizenActivity
        from .search import search
        from .services import citizens_audio_room_state_group_name

        mark_as_read, mark_as_unread = make_read_status_markers(ReadStatus.ContentType.CITIZEN)
        register_feed_provider('citizen', get_items=get_feed_items, mark_as_read=mark_as_read, mark_as_unread=mark_as_unread)
        register_search_provider('citizen', search=search)
        register_dashboard_provider('obywatele', get_context=get_dashboard_context)
        register_notification_preference_provider(notification_preferences)
        register_realtime_group_provider('citizens_audio_room_state', citizens_audio_room_state_group_name)

        post_save.connect(invalidate_feed_cache_on_change, sender=CitizenActivity)
        post_delete.connect(invalidate_feed_cache_on_change, sender=CitizenActivity)
