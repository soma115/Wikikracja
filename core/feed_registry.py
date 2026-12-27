"""Registry for per-application feed item providers and read-state hooks.

Each application that contributes items to the unified activity feed:
1. implements `get_feed_items(since)` in `<app>/feed.py`;
2. implements `mark_as_read(object_id, user)` and `mark_as_unread(object_id, user)`
   for its content type (the storage mechanism is up to the app: `ReadStatus`,
   `Room.seen_by`, its own table, etc.);
3. registers everything in `<app>/apps.py::ready()`.

`home` no longer needs to import models from other apps to build, mark or unmark
feed items.

Repeated identical registrations are harmless; reusing a content type for a
different provider raises `ValueError`.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

FeedProvider = Callable[[datetime], list[dict]]
ItemsByIdsHook = Callable[[set[int]], list[dict]]
MarkHook = Callable[[int, object], None]
PrepareItemsHook = Callable[[list[dict], object], list[Optional[dict]]]
PrepareDigestItemsHook = Callable[[list[dict], object, datetime], list[Optional[dict]]]
UnreadCountHook = Callable[[list[dict], object, dict[str, set[int]]], int]

DIGEST_GROUP_ID = '_digest_group_id'


@dataclass
class FeedEntry:
    content_type: str
    get_items: FeedProvider
    mark_as_read: Optional[MarkHook] = None
    mark_as_unread: Optional[MarkHook] = None
    prepare_items: Optional[PrepareItemsHook] = None
    prepare_digest_items: Optional[PrepareDigestItemsHook] = None
    get_items_by_ids: Optional[ItemsByIdsHook] = None
    count_unread_items: Optional[UnreadCountHook] = None


_providers: dict[str, FeedEntry] = {}


def empty_feed_items(_since: datetime) -> list[dict]:
    """Return no items for providers that only resolve feed entries by ID."""
    return []


def register_feed_provider(
    content_type: str,
    *,
    get_items: FeedProvider,
    mark_as_read: Optional[MarkHook] = None,
    mark_as_unread: Optional[MarkHook] = None,
    prepare_items: Optional[PrepareItemsHook] = None,
    prepare_digest_items: Optional[PrepareDigestItemsHook] = None,
    get_items_by_ids: Optional[ItemsByIdsHook] = None,
    count_unread_items: Optional[UnreadCountHook] = None,
) -> None:
    entry = FeedEntry(
        content_type=content_type,
        get_items=get_items,
        mark_as_read=mark_as_read,
        mark_as_unread=mark_as_unread,
        prepare_items=prepare_items,
        prepare_digest_items=prepare_digest_items,
        get_items_by_ids=get_items_by_ids,
        count_unread_items=count_unread_items,
    )
    existing = _providers.get(content_type)
    if existing is not None:
        if existing == entry:
            return
        raise ValueError(f"Feed provider already registered for content type {content_type!r}.")
    _providers[content_type] = entry


def get_provider(content_type: str) -> Optional[FeedEntry]:
    return _providers.get(content_type)


def collect_feed_items(since: datetime) -> list[dict]:
    items = []
    for entry in _providers.values():
        items.extend(entry.get_items(since))
    return items
