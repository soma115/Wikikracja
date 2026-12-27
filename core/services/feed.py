import logging
from datetime import datetime
from datetime import timedelta as td
from datetime import timezone as dt_timezone
from functools import lru_cache
from itertools import islice

from django.core.cache import cache
from django.utils import timezone

from core.feed_registry import DIGEST_GROUP_ID, collect_feed_items, get_provider
from core.models import FeedBookmark, ReadStatus

log = logging.getLogger(__name__)

FEED_CACHE_KEY = "feed_raw_v8"
FEED_CACHE_TTL = 3600
FEED_DAYS = 90
FEED_PREPARE_BATCH_SIZE = 64


def invalidate_feed_cache():
    try:
        cache.delete(FEED_CACHE_KEY)
    except Exception:
        log.warning("Could not invalidate feed cache; cache backend unavailable.", exc_info=True)


def build_read_status_map(user):
    read_status_map = {}
    for content_type, object_id in ReadStatus.objects.filter(user=user).values_list('content_type', 'object_id'):
        read_status_map.setdefault(content_type, set()).add(object_id)
    return read_status_map


def build_bookmark_map(user):
    """Return a set of (content_type, object_id) tuples bookmarked by the user."""
    return set(FeedBookmark.objects.filter(user=user).values_list('content_type', 'object_id'))


def _bookmark_key(item):
    return (item.get('bookmark_content_type', item['content_type']), item.get('bookmark_object_id', item['object_id']))


def _read_status_map_for_items(user, items):
    keys = {(item['content_type'], item['object_id']) for item in items}
    if not keys:
        return {}

    content_types = {content_type for content_type, _object_id in keys}
    object_ids = {object_id for _content_type, object_id in keys}
    read_status_map = {}
    statuses = ReadStatus.objects.filter(user=user, content_type__in=content_types, object_id__in=object_ids).values_list('content_type', 'object_id')
    for content_type, object_id in statuses:
        if (content_type, object_id) in keys:
            read_status_map.setdefault(content_type, set()).add(object_id)
    return read_status_map


def _bookmark_map_for_items(user, items):
    keys = {_bookmark_key(item) for item in items}
    if not keys:
        return set()

    content_types = {content_type for content_type, _object_id in keys}
    object_ids = {object_id for _content_type, object_id in keys}
    bookmarks = FeedBookmark.objects.filter(user=user, content_type__in=content_types, object_id__in=object_ids).values_list('content_type', 'object_id')
    return set(bookmarks) & keys


def toggle_feed_bookmark(user, content_type: str, object_id: int) -> bool:
    """Toggle bookmark state for a feed item. Returns True if now bookmarked."""
    bookmark, created = FeedBookmark.objects.get_or_create(user=user, content_type=content_type, object_id=object_id)
    if not created:
        bookmark.delete()
        return False
    return True


def get_bookmarked_items(user):
    """Return feed items bookmarked by the user, newest bookmark first."""
    bookmarks = list(FeedBookmark.objects.filter(user=user).order_by('-created_at'))
    if not bookmarks:
        return []
    item_by_key = {_bookmark_key(item): item for item in generate_feed_raw()}
    raw_chat_keys = {key for key, item in item_by_key.items() if item['content_type'] == 'room_messages'}
    missing_ids_by_type = {}
    for bookmark in bookmarks:
        if (bookmark.content_type, bookmark.object_id) not in item_by_key:
            missing_ids_by_type.setdefault(bookmark.content_type, set()).add(bookmark.object_id)
    for content_type, ids in missing_ids_by_type.items():
        provider = get_provider(content_type)
        if provider and provider.get_items_by_ids:
            items = provider.get_items_by_ids(ids)
            if provider.prepare_items:
                items = provider.prepare_items(items, user)
            item_by_key.update((_bookmark_key(item), item) for item in items if item is not None)

    chat_provider = get_provider('room_messages')
    if chat_provider and chat_provider.prepare_items:
        chat_keys = [(bookmark.content_type, bookmark.object_id) for bookmark in bookmarks if bookmark.content_type == 'room_messages' and (bookmark.content_type, bookmark.object_id) in raw_chat_keys]
        chat_items = [item_by_key[key] for key in chat_keys]
        for key, item in zip(chat_keys, chat_provider.prepare_items(chat_items, user), strict=True):
            if item is None:
                item_by_key.pop(key, None)
            else:
                item_by_key[key] = item

    read_status_map = build_read_status_map(user)
    items = []
    for bookmark in bookmarks:
        item = item_by_key.get((bookmark.content_type, bookmark.object_id))
        if item is None:
            continue
        item = dict(item)
        item['is_read'] = item['object_id'] in read_status_map.get(item['content_type'], set())
        item['is_bookmarked'] = True
        items.append(item)
    return items


def generate_feed_raw():
    """
    Fetch all feed data WITHOUT user-specific is_read flags.
    Result is cached globally in Redis (TTL 1h). Each item stores
    content_type + object_id so is_read can be attached per-request.
    Invalidated by app-specific signals when feed-related models change.
    """
    cached = cache.get(FEED_CACHE_KEY)
    if cached is not None:
        return cached

    since = timezone.now() - td(days=FEED_DAYS)
    feed_items = collect_feed_items(since)

    events_items = [i for i in feed_items if i['content_type'] == 'event']
    other_items = [i for i in feed_items if i['content_type'] != 'event']
    events_items.sort(key=lambda x: x['timestamp'])
    other_items.sort(key=lambda x: x['timestamp'], reverse=True)
    feed_items = events_items + other_items

    cache.set(FEED_CACHE_KEY, feed_items, FEED_CACHE_TTL)
    return feed_items


def _prepare_provider_items(raw_items, user, since=None):
    batches = {}
    for item in raw_items:
        batches.setdefault(item['content_type'], []).append(item)

    prepared = {}
    for content_type, batch in batches.items():
        provider = get_provider(content_type)
        if provider is None:
            continue
        hook = provider.prepare_items if since is None else provider.prepare_digest_items
        if hook is None:
            continue
        copies = [dict(item) for item in batch]
        results = hook(copies, user) if since is None else hook(copies, user, since)
        if len(results) != len(batch):
            raise ValueError(f"Feed provider {content_type} must return one result per input item")
        prepared[content_type] = iter(results)
    return prepared


def generate_feed_items(user):
    """Generate unified chronological feed for a user, with is_read and is_bookmarked attached per-request."""
    raw_items = generate_feed_raw()
    read_status_map = build_read_status_map(user)
    bookmark_map = build_bookmark_map(user)

    prepared = _prepare_provider_items(raw_items, user)

    feed_items = []
    for item in raw_items:
        ct = item['content_type']
        if ct in prepared:
            item = next(prepared[ct])
            if item is None:
                continue
        if 'is_read' not in item:
            item = {**item, 'is_read': item['object_id'] in read_status_map.get(ct, ())}
        item['is_bookmarked'] = _bookmark_key(item) in bookmark_map
        feed_items.append(item)

    return feed_items


def generate_recent_feed_items(user, *, limit: int, unread_only: bool = False):
    """Prepare only enough recent non-event items for the dashboard preview."""
    if limit <= 0:
        return []

    raw_items = (item for item in generate_feed_raw() if item['content_type'] != 'event')
    seen_room_ids = set()
    feed_items = []

    while batch := list(islice(raw_items, FEED_PREPARE_BATCH_SIZE)):
        prepared = _prepare_provider_items(batch, user)
        read_status_map = _read_status_map_for_items(user, batch)
        bookmark_map = _bookmark_map_for_items(user, batch)

        for raw_item in batch:
            content_type = raw_item['content_type']
            item = next(prepared[content_type]) if content_type in prepared else raw_item
            if item is None:
                continue

            if 'is_read' not in item:
                item = {**item, 'is_read': item['object_id'] in read_status_map.get(content_type, ())}
            if unread_only and item['is_read']:
                continue

            if content_type == 'room_messages':
                room_id = item['room_id']
                if room_id in seen_room_ids:
                    continue
                seen_room_ids.add(room_id)

            item = {**item, 'is_bookmarked': _bookmark_key(item) in bookmark_map}
            feed_items.append(item)
            if len(feed_items) >= limit:
                return feed_items

    return feed_items


def get_unread_count(user, items=None):
    """Return the number of unread feed items for a user."""
    if items is not None:
        return sum(1 for item in items if not item['is_read'])

    read_status_map = build_read_status_map(user)
    batches = {}
    for item in generate_feed_raw():
        batches.setdefault(item['content_type'], []).append(item)

    unread_count = 0
    for content_type, batch in batches.items():
        provider = get_provider(content_type)
        if provider and provider.count_unread_items:
            unread_count += provider.count_unread_items(batch, user, read_status_map)
            continue

        if provider and provider.prepare_items:
            prepared_items = provider.prepare_items([dict(item) for item in batch], user)
            if len(prepared_items) != len(batch):
                raise ValueError(f"Feed provider {content_type} must return one result per input item")
        else:
            prepared_items = batch

        for item in prepared_items:
            if item is None:
                continue
            if not item.get('is_read', item['object_id'] in read_status_map.get(content_type, ())):
                unread_count += 1

    return unread_count


def _normalize_content_type(content_type: str) -> str:
    """Frontend sometimes uses the legacy alias 'message' for chat rooms."""
    return 'room_messages' if content_type == 'message' else content_type


def mark_feed_item_as_read(content_type: str, object_id: int, user) -> None:
    """Dispatch mark-as-read to the feed provider for the given content type."""
    content_type = _normalize_content_type(content_type)
    provider = get_provider(content_type)
    if provider is None or provider.mark_as_read is None:
        raise ValueError(f"Unsupported feed content type: {content_type}")
    provider.mark_as_read(object_id, user)


def mark_feed_item_as_unread(content_type: str, object_id: int, user) -> None:
    """Dispatch mark-as-unread to the feed provider for the given content type."""
    content_type = _normalize_content_type(content_type)
    provider = get_provider(content_type)
    if provider is None or provider.mark_as_unread is None:
        raise ValueError(f"Unsupported feed content type: {content_type}")
    provider.mark_as_unread(object_id, user)


def mark_all_feed_items_as_read(user, feed_items=None) -> int:
    """Mark unread feed items for the user as read and return the count."""
    if feed_items is None:
        feed_items = generate_feed_items(user)
    count = 0
    for item in feed_items:
        if not item['is_read']:
            content_type = _normalize_content_type(item['content_type'])
            provider = get_provider(content_type)
            if provider is None or provider.mark_as_read is None:
                continue
            provider.mark_as_read(item['object_id'], user)
            count += 1
    return count


@lru_cache(maxsize=None)
def make_read_status_markers(content_type: str):
    """Return a generic (mark_as_read, mark_as_unread) pair backed by ReadStatus.

    Most feed providers only differ by their ``ReadStatus.ContentType`` constant,
    so this factory removes the duplicated marker functions in ``<app>/feed.py``.
    """

    def mark_as_read(object_id: int, user) -> None:
        ReadStatus.objects.get_or_create(user=user, content_type=content_type, object_id=object_id)

    def mark_as_unread(object_id: int, user) -> None:
        ReadStatus.objects.filter(user=user, content_type=content_type, object_id=object_id).delete()

    return mark_as_read, mark_as_unread


def invalidate_feed_cache_on_change(sender, **kwargs) -> None:
    """Generic signal receiver that invalidates the global feed cache."""
    invalidate_feed_cache()


def _digest_group_key(item):
    """Return a grouping key for a feed item used in email digests.

    Citizen activities are grouped per user, room messages per room,
    and other content types per object.
    """
    ct = item['content_type']
    if DIGEST_GROUP_ID in item:
        return (ct, item[DIGEST_GROUP_ID])
    if ct == 'citizen':
        author = item.get('author')
        return (ct, author.id if author else item['object_id'])
    return (ct, item['object_id'])


def _sort_digest_items(items):
    """Sort recent changes before upcoming calendar occurrences."""
    epoch = timezone.datetime(1970, 1, 1, tzinfo=dt_timezone.utc)
    events = [i for i in items if i['content_type'] == 'event' and i.get('activity_kind') != 'change']
    event_changes = [i for i in items if i['content_type'] == 'event' and i.get('activity_kind') == 'change']
    others = [i for i in items if i['content_type'] != 'event']
    events.sort(key=lambda x: x['timestamp'] or epoch)
    event_changes.sort(key=lambda x: x['timestamp'] or epoch, reverse=True)
    others.sort(key=lambda x: x['timestamp'] or epoch, reverse=True)
    return others + event_changes + events


def build_user_digest(user, since):
    """Build a personalized list of activity items for an email digest.

    Aggregates multiple feed rows for the same user/room/object into one
    item and counts how many new messages appeared in chat rooms since
    `since`. Upcoming calendar occurrences are kept separate from recent event changes.
    """
    raw_items = collect_feed_items(since)
    prepared = _prepare_provider_items(raw_items, user, since)

    user_items = []
    for item in raw_items:
        ct = item['content_type']
        if ct in prepared:
            item = next(prepared[ct])
            if item is None:
                continue
        else:
            # ReadStatus tracking is irrelevant for email digests.
            item = {**item, 'update_count': 1}

        ts = item.get('timestamp')

        # Skip non-event items that are older than the digest window.
        if ts is not None and ts < since and ct != 'event':
            continue

        user_items.append(item)

    now = timezone.now()
    next_day = timezone.localdate(now) + td(days=1)
    event_horizon = timezone.make_aware(datetime.combine(next_day + td(days=1), datetime.min.time()))
    upcoming_event_ids = {
        item['object_id'] for item in user_items if item['content_type'] == 'event' and item.get('activity_kind') != 'change' and item.get('timestamp') is not None and now <= item['timestamp'] < event_horizon
    }
    user_items = [item for item in user_items if not (item['content_type'] == 'event' and item.get('activity_kind') == 'change' and item['object_id'] in upcoming_event_ids)]

    # Aggregate multiple activities for the same citizen/room/object.
    grouped = {}
    counts = {}
    for item in user_items:
        key = _digest_group_key(item)
        if key not in grouped or (item.get('timestamp') and (not grouped[key].get('timestamp') or item['timestamp'] > grouped[key]['timestamp'])):
            grouped[key] = item
        counts[key] = counts.get(key, 0) + 1

    aggregated = []
    for key, item in grouped.items():
        item = {**item, 'update_count': counts[key]}
        item.pop(DIGEST_GROUP_ID, None)
        # Include all of tomorrow in the current timezone, even across DST changes.
        if item['content_type'] == 'event' and item.get('activity_kind') != 'change':
            ts = item.get('timestamp')
            if ts is None or ts < now or ts >= event_horizon:
                continue
        aggregated.append(item)

    return _sort_digest_items(aggregated)
