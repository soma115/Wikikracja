from django.apps import AppConfig


class MeetingsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'meetings'

    def ready(self):
        from core.realtime_state_registry import register_realtime_state_provider

        from .services.topic import initial_state as topic_initial_state
        from .services.transcription import get_state

        register_realtime_state_provider('transcription_state', get_state)
        register_realtime_state_provider('meeting_topic_state', topic_initial_state)
