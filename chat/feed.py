from django.db.models import Prefetch, Q
from django.utils import timezone

from core.feed_registry import DIGEST_GROUP_ID
from core.richtext import plain_text
from core.utils import user_display_name

from .models import Message, Room
from .room_repository import ChatRoomRepository
from .services import extract_mentions


def _room_feed_context(room, allowed_users):
    return {
        'content_type': 'room_messages',
        'title': room.clean_title(),
        'room_id': room.id,
        '_is_public': room.public,
        '_is_direct_message': room.is_direct_message and len(allowed_users) == 2,
        '_allowed_user_ids': {user.id for user in allowed_users},
        '_allowed_names': {user.id: user_display_name(user) for user in allowed_users},
    }


def _message_feed_item(message, room_context):
    if message.sender is None and not message.anonymous:
        return None
    return {
        **room_context,
        'url': f"/chat/#room_id={message.room_id}&message_id={message.id}",
        'description': plain_text(message.text),
        'author': None if message.anonymous else message.sender,
        'timestamp': message.time,
        'object_id': message.id,
    }


def get_feed_items(since: timezone.datetime) -> list[dict]:
    """Return feed items for non-archived chat rooms with recent messages."""
    recent_messages = Message.objects.filter(time__gte=since).select_related('sender', 'sender__uzytkownik')
    all_rooms = Room.objects.filter(archived=False).prefetch_related('allowed', Prefetch('messages', queryset=recent_messages, to_attr='feed_messages'))

    items = []
    for room in all_rooms:
        allowed_users = list(room.allowed.all())
        room_context = _room_feed_context(room, allowed_users)
        messages = sorted(room.feed_messages, key=lambda m: m.time, reverse=True)
        for msg in messages:
            item = _message_feed_item(msg, room_context)
            if item is not None:
                items.append(item)
    return items


def get_items_by_ids(message_ids: set[int]) -> list[dict]:
    """Build feed items for bookmarked messages outside the recent feed window."""
    messages = Message.objects.filter(pk__in=message_ids).select_related('room', 'sender', 'sender__uzytkownik').prefetch_related('room__allowed', 'room__allowed__uzytkownik')
    room_contexts = {}
    items = []
    for message in messages:
        if message.room_id not in room_contexts:
            room = message.room
            room_contexts[room.id] = _room_feed_context(room, list(room.allowed.all()))
        item = _message_feed_item(message, room_contexts[message.room_id])
        if item is not None:
            items.append(item)
    return items


def _visible_item(item, user) -> dict | None:
    # rooms: filter to rooms the user has access to
    if not item.get('_is_public') and user.id not in item.get('_allowed_user_ids', set()):
        return None
    item = {**item}
    if item.get('_is_direct_message'):
        other = next((name for uid, name in item.get('_allowed_names', {}).items() if uid != user.id), None)
        if other:
            item['title'] = other
    return item


def prepare_items(items, user) -> list[dict | None]:
    if not items:
        return []

    message_ids = [item['object_id'] for item in items]
    read_message_ids = set(Message.objects.filter(id__in=message_ids).filter(Q(sender_id=user.id) | Q(read_by__user_id=user.id)).values_list('id', flat=True))
    seen_room_ids = set(user.seen_rooms.values_list('id', flat=True))

    prepared_items = []
    for item in items:
        item = _visible_item(item, user)
        if item is not None:
            item['is_read'] = item['object_id'] in read_message_ids or item['room_id'] in seen_room_ids
            item['message_count'] = 1
        prepared_items.append(item)
    return prepared_items


def count_unread_feed_items(items, user, _read_status_map) -> int:
    """Count visible unread feed messages without preparing every feed row."""
    seen_room_ids = set(user.seen_rooms.values_list('id', flat=True))
    message_ids = {item['object_id'] for item in items if (item.get('_is_public') or user.id in item.get('_allowed_user_ids', set())) and item['room_id'] not in seen_room_ids}
    if not message_ids:
        return 0

    read_message_ids = set(Message.objects.filter(pk__in=message_ids).filter(Q(sender_id=user.id) | Q(read_by__user_id=user.id)).values_list('pk', flat=True))
    return len(message_ids - read_message_ids)


def _chat_digest_stats(user, room_ids, since):
    """Return ({room_id: message_count}, {mentioned_room_id, ...}) since `since`.

    Uses a single query regardless of the number of rooms or messages. Counts
    messages sent by someone else and detects @mentions of `user` in one pass.
    """
    if not room_ids:
        return {}, set()

    counts = {}
    mentioned_rooms = set()
    username = user.username.casefold()
    messages = Message.objects.filter(room_id__in=room_ids, time__gte=since).exclude(sender=user).exclude(room__is_inbox=True).exclude(room__system_key='inbox').values('room_id', 'text')
    for msg in messages:
        room_id = msg['room_id']
        counts[room_id] = counts.get(room_id, 0) + 1
        if any(mention.casefold() == username for mention in extract_mentions(msg['text'])):
            mentioned_rooms.add(room_id)
    return counts, mentioned_rooms


def prepare_digest_items(items, user, since) -> list[dict | None]:
    if not items:
        return []

    room_ids = [item['room_id'] for item in items]
    chat_counts, mentioned_room_ids = _chat_digest_stats(user, room_ids, since)

    prepared_items = []
    for item in items:
        item = _visible_item(item, user)
        if item is not None:
            msg_count = chat_counts.get(item['room_id'], 0)
            if msg_count == 0:
                item = None
            else:
                item['message_count'] = msg_count
                item['update_count'] = msg_count
                item['is_mentioned'] = item['room_id'] in mentioned_room_ids
                item[DIGEST_GROUP_ID] = item['room_id']
        prepared_items.append(item)
    return prepared_items


def mark_as_read(object_id: int, user) -> None:
    try:
        message = Message.objects.select_related('room').get(pk=object_id)
        ChatRoomRepository(user).mark_message_read_for_user_sync(message)
    except Message.DoesNotExist:
        pass


def mark_as_unread(object_id: int, user) -> None:
    try:
        message = Message.objects.select_related('room').get(pk=object_id)
        ChatRoomRepository(user).mark_message_unread_for_user_sync(message)
    except Message.DoesNotExist:
        pass
