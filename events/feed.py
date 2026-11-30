from datetime import timedelta as td

from django.utils import timezone

from core.feed_registry import DIGEST_GROUP_ID
from core.richtext import plain_text

from .models import Event


def _event_feed_item(event, *, timestamp, activity_kind):
    item = {
        'content_type': 'event',
        'title': event.title,
        'description': plain_text(event.description or '', 125),
        'author': None,
        'timestamp': timestamp,
        'url': f"/events/{event.pk}/",
        'object_id': event.pk,
        'activity_kind': activity_kind,
    }
    if activity_kind == 'change':
        item['bookmark_content_type'] = 'event_change'
        item['bookmark_object_id'] = event.pk
        item[DIGEST_GROUP_ID] = f'change:{event.pk}'
    return item


def get_change_feed_items_by_ids(event_ids: set[int]) -> list[dict]:
    events = Event.objects.filter(pk__in=event_ids)
    return [_event_feed_item(event, timestamp=event.updated_at, activity_kind='change') for event in events]


def get_feed_items(since: timezone.datetime) -> list[dict]:
    """Return recently changed events and upcoming event occurrences."""
    items = []
    changed_events = Event.objects.filter(updated_at__gte=since).order_by('-updated_at')
    items.extend(_event_feed_item(event, timestamp=event.updated_at, activity_kind='change') for event in changed_events)

    events = Event.objects.filter(is_active=True).select_related()
    upcoming_events = []
    for event in events:
        next_occurrence = event.get_next_occurrence()
        if next_occurrence and next_occurrence >= timezone.now() - td(days=1):
            upcoming_events.append((event, next_occurrence))
    upcoming_events.sort(key=lambda item: item[1])

    for event, next_occurrence in upcoming_events:
        items.append(_event_feed_item(event, timestamp=next_occurrence, activity_kind='upcoming'))
    return items
