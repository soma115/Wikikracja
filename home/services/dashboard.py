import logging

from core.dashboard_registry import collect_dashboard_context, collect_group_settings_context, collect_public_context
from core.services.feed import generate_recent_feed_items, get_bookmarked_items, get_unread_count
from site_settings.models import QuickLink

log = logging.getLogger(__name__)


# All data-tile-id values rendered on the authenticated dashboard (home.html).
DASHBOARD_TILE_IDS = frozenset(
    {
        'onboarding',
        'activity',
        'community-map',
        'upcoming-events',
        'surveys',
        'my-tasks',
        'featured-documents',
        'voting',
        'chat',
        'finances',
        'new-people',
        'skills-resources',
        'bookmarks',
        'calendar',
        'active-users',
    }
)


def _get_last_feed_items(feed_items):
    last_feed_items = []
    seen_room_ids = set()
    for item in feed_items:
        if item['content_type'] == 'event':
            continue
        if item['content_type'] == 'room_messages':
            if item['room_id'] in seen_room_ids:
                continue
            seen_room_ids.add(item['room_id'])
        last_feed_items.append(item)
        if len(last_feed_items) == 6:
            break
    return last_feed_items


def build_dashboard_context(user, feed_items=None, filter_unread=False, month_param=''):
    """Build the dashboard context, loading only its recent activity preview."""
    if feed_items is None:
        request_unread_count = get_unread_count(user)
        feed_items = generate_recent_feed_items(user, limit=6, unread_only=filter_unread)
        last_feed_items = feed_items
    else:
        request_unread_count = get_unread_count(user, feed_items)
        if filter_unread:
            feed_items = [item for item in feed_items if not item['is_read']]
        last_feed_items = _get_last_feed_items(feed_items)

    context = collect_dashboard_context(user, month_param)
    context.update(
        {
            'feed_items': feed_items,
            'filter_unread': filter_unread,
            'last_feed_items': last_feed_items,
            'bookmarked_items': get_bookmarked_items(user),
            '_unread_count': request_unread_count,
            'quick_links': list(QuickLink.objects.order_by('order')),
            'hidden_tiles': getattr(getattr(user, 'uzytkownik', None), 'dashboard_hidden_tiles', None) or [],
        }
    )
    return context


def get_public_context():
    """Build context for the public landing page (anonymous user)."""
    context = collect_public_context()
    context.setdefault('start', None)
    return context


def get_group_settings_context(user):
    """Build context for the group settings page."""
    context = collect_group_settings_context(user)
    context['quick_links'] = list(QuickLink.objects.order_by('order'))
    return context
