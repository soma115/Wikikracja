import json
import logging
import os
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from chat.exceptions import ClientError
from chat.federation import deactivate_federated_room, discover_instance, ensure_federated_room, generate_federation_outbound_secret, normalize_instance_url, set_federation_inbound_secret
from chat.room_repository import ChatRoomRepository
from core.search_registry import collect_search_results
from core.services import feed as feed_service
from core.utils import default_toolbar_views
from site_settings.models import QuickLink, SiteParameters
from site_settings.services import get_branding_version

from .link_titles import resolve_link_titles
from .services import dashboard as dashboard_service

log = logging.getLogger(__name__)

ALL_SEARCH_CATS = ['post', 'task', 'decision', 'survey', 'event', 'citizen', 'chat']
ACTIVITY_CONTENT_TYPES = (
    ('', _('All')),
    ('post', _('Documents')),
    ('task', _('Activities')),
    ('decision', _('Votings')),
    ('survey', _('Ankiety')),
    ('event', _('Calendar')),
    ('transaction', _('Resources')),
    ('citizen', _('Citizens')),
    ('room_messages', _('Chat')),
)


@require_GET
def healthz_live(request: HttpRequest):
    return HttpResponse('ok', content_type='text/plain')


@require_GET
def healthz_ready(request: HttpRequest):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        cache.get('healthz')
    except Exception:
        return HttpResponse('not ready', status=503, content_type='text/plain')
    return HttpResponse('ok', content_type='text/plain')


def home(request: HttpRequest):
    if not request.user.is_authenticated:
        return render(request, 'home/home.html', dashboard_service.get_public_context())

    # Check if we should filter to show only unread items
    # Priority: URL parameter > session (synced from localStorage)
    url_filter = request.GET.get('filter')

    if url_filter is not None:
        # URL parameter takes precedence
        filter_unread = url_filter == 'unread'
        # Update session to match URL
        request.session['show_unread_only'] = filter_unread
    elif 'show_unread_only' in request.session:
        # Use saved preference from session (synced from localStorage)
        filter_unread = request.session['show_unread_only']
    else:
        # Default: show all items
        filter_unread = False

    context = dashboard_service.build_dashboard_context(request.user, filter_unread=filter_unread, month_param=request.GET.get('month', ''))
    context.update({'map_data_url': reverse('obywatele:mapa_data'), 'map_tiles_url': settings.MAP_TILES_URL, 'map_tiles_attribution': settings.MAP_TILES_ATTRIBUTION})
    # Expose feed unread count for context processors (e.g. topbar notif bell).
    request._unread_count = context.pop('_unread_count')

    return render(request, 'home/home.html', context)


def _build_activity_query(sort, order, is_filtered, active_types, filter_unread, filter_bookmarks, toggle=None):
    """Build an activity page query string. toggle='unread' or 'bookmarks' flips that flag."""
    parts = []
    if is_filtered:
        parts.append('filtered=1')
        parts.extend(f'type={t}' for t in active_types)
    flags = {'unread': filter_unread, 'bookmarks': filter_bookmarks}
    for name, flag in flags.items():
        if name == toggle:
            if not flag:
                parts.append(f'{name}=1')
        else:
            if flag:
                parts.append(f'{name}=1')
    if sort == 'none':
        parts.append('sort=none')
    else:
        parts.append(f'sort={sort}')
        parts.append(f'order={order}')
    return '?' + '&'.join(parts)


def _get_filtered_activity_items(user, params, all_items=None):
    all_items = all_items if all_items is not None else feed_service.generate_feed_items(user)
    recent_bookmark_keys = {(item.get('bookmark_content_type', item['content_type']), item.get('bookmark_object_id', item['object_id'])) for item in all_items}
    older_bookmarked_items = [
        item for item in feed_service.get_bookmarked_items(user) if (item.get('bookmark_content_type', item['content_type']), item.get('bookmark_object_id', item['object_id'])) not in recent_bookmark_keys
    ]

    filter_unread = params.get('unread') == '1'
    filter_bookmarks = params.get('bookmarks') == '1'
    feed_items = all_items
    if filter_unread:
        feed_items = [item for item in feed_items if not item['is_read']]
    if filter_bookmarks:
        feed_items = [item for item in feed_items if item.get('is_bookmarked')]
        feed_items.extend(item for item in older_bookmarked_items if not filter_unread or not item['is_read'])

    all_type_values = {content_type for content_type, _label in ACTIVITY_CONTENT_TYPES if content_type}
    active_types = [content_type for content_type in params.getlist('type') if content_type in all_type_values]
    if active_types:
        active_types_set = set(active_types)
        feed_items = [item for item in feed_items if item['content_type'] in active_types_set]

    return feed_items, older_bookmarked_items, active_types


@login_required
def activity_page(request):
    all_items = feed_service.generate_feed_items(request.user)
    unread_count = feed_service.get_unread_count(request.user, all_items)
    feed_items, older_bookmarked_items, active_types = _get_filtered_activity_items(request.user, request.GET, all_items)
    bookmark_count = sum(1 for item in all_items if item.get('is_bookmarked')) + len(older_bookmarked_items)
    request._unread_count = unread_count

    filter_unread = request.GET.get('unread') == '1'
    filter_bookmarks = request.GET.get('bookmarks') == '1'

    is_filtered = request.GET.get('filtered') == '1'
    selectable_types = [content_type for content_type in ACTIVITY_CONTENT_TYPES if content_type[0]]
    all_type_values = {content_type for content_type, _label in selectable_types}
    # When the filter form was not used, an empty selection means "all".
    selected_types = list(active_types) if is_filtered else (list(all_type_values) if not active_types else list(active_types))
    all_types_selected = set(selected_types) == all_type_values

    # Sort
    sort = request.GET.get('sort', 'date')
    if sort not in ('date', 'none'):
        sort = 'date'
    order = request.GET.get('order', 'desc') if sort != 'none' else None
    if order not in ('asc', 'desc', None):
        order = 'desc'
    if sort == 'date':
        feed_items.sort(key=lambda item: (item['timestamp'] is not None, item['timestamp']), reverse=(order == 'desc'))

    state = order if sort == 'date' else 'none'
    next_state = 'asc' if state == 'none' else 'desc' if state == 'asc' else 'none'
    sort_url = _build_activity_query('date' if next_state != 'none' else 'none', next_state if next_state != 'none' else None, is_filtered, active_types, filter_unread, filter_bookmarks)
    unread_filter_url = _build_activity_query(sort, order, is_filtered, active_types, filter_unread, filter_bookmarks, toggle='unread')
    bookmarks_filter_url = _build_activity_query(sort, order, is_filtered, active_types, filter_unread, filter_bookmarks, toggle='bookmarks')
    toolbar_sort_items = [{"url": sort_url, "label": _("Date"), "active": state != 'none', "state": state, "pre_icon": "clock", "icon": "up" if state == "asc" else "down" if state == "desc" else None}]
    toolbar_views = default_toolbar_views()

    return render(
        request,
        'home/activity.html',
        {
            'feed_items': feed_items,
            'active_types': active_types,
            'is_filtered': is_filtered,
            'selected_types': selected_types,
            'all_types_selected': all_types_selected,
            'selectable_types': selectable_types,
            'sort': sort,
            'order': order,
            'filter_unread': filter_unread,
            'filter_bookmarks': filter_bookmarks,
            'unread_filter_url': unread_filter_url,
            'bookmarks_filter_url': bookmarks_filter_url,
            'unread_count': unread_count,
            'bookmark_count': bookmark_count,
            'content_types': ACTIVITY_CONTENT_TYPES,
            'toolbar_sort_items': toolbar_sort_items,
            'toolbar_views': toolbar_views,
        },
    )


@login_required
@require_POST
def mark_as_read(request):
    """Mark a feed item as read"""
    content_type = request.POST.get('content_type')
    object_id = request.POST.get('object_id')

    if not content_type or not object_id:
        return JsonResponse({'success': False, 'error': 'Missing parameters'})

    try:
        object_id = int(object_id)
        feed_service.mark_feed_item_as_read(content_type, object_id, request.user)
        return JsonResponse({'success': True})

    except ValueError:
        return JsonResponse({'success': False, 'error': 'Invalid parameters'})


@login_required
@require_POST
def mark_all_read(request):
    """Mark the activity items matching the current view filters as read."""
    try:
        feed_items, _older_bookmarked_items, _active_types = _get_filtered_activity_items(request.user, request.GET)
        count = feed_service.mark_all_feed_items_as_read(request.user, feed_items)
        return JsonResponse({'success': True, 'marked_count': count})

    except Exception as e:
        log.exception("Error marking all as read for user %s: %s", request.user.id, e)
        return JsonResponse({'success': False, 'error': 'Internal server error'})


@login_required
@require_POST
def save_filter_state(request):
    """Save filter state in session"""
    try:
        filter_state = request.POST.get('show_unread_only', 'false').lower() == 'true'
        request.session['show_unread_only'] = filter_state
        request.session.modified = True
        return JsonResponse({'success': True})
    except Exception as e:
        log.exception("Error saving filter state: %s", e)
        return JsonResponse({'success': False, 'error': 'Internal server error'})


@login_required
@require_POST
def dashboard_tiles(request):
    """Persist the set of hidden dashboard tiles for the current user."""
    try:
        payload = json.loads(request.body)
    except (AttributeError, json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)
    hidden = payload.get('hidden') if isinstance(payload, dict) else None
    if not isinstance(hidden, list) or not all(isinstance(tile_id, str) for tile_id in hidden):
        return JsonResponse({'success': False, 'error': 'Invalid tiles'}, status=400)
    if any(tile_id not in dashboard_service.DASHBOARD_TILE_IDS for tile_id in hidden):
        return JsonResponse({'success': False, 'error': 'Unknown tiles'}, status=400)
    profile = getattr(request.user, 'uzytkownik', None)
    if profile is None:
        return JsonResponse({'success': False, 'error': 'No profile'}, status=400)
    profile.dashboard_hidden_tiles = sorted(set(hidden))
    profile.save(update_fields=['dashboard_hidden_tiles'])
    return JsonResponse({'success': True, 'hidden': profile.dashboard_hidden_tiles})


@login_required
@require_POST
def toggle_bookmark(request):
    """Toggle bookmark state for a feed item."""
    content_type = request.POST.get('content_type')
    object_id = request.POST.get('object_id')

    if not content_type or not object_id:
        return JsonResponse({'success': False, 'error': 'Missing parameters'})

    try:
        object_id = int(object_id)
        if content_type == 'room_messages':
            try:
                ChatRoomRepository(request.user).get_accessible_message_sync(object_id)
            except ClientError:
                return JsonResponse({'success': False, 'error': 'Message not available'}, status=404)
        is_bookmarked = feed_service.toggle_feed_bookmark(request.user, content_type, object_id)
        return JsonResponse({'success': True, 'is_bookmarked': is_bookmarked})
    except ValueError:
        return JsonResponse({'success': False, 'error': 'Invalid parameters'})


@login_required
@require_POST
def mark_unread(request):
    """Mark a feed item as unread"""
    content_type = request.POST.get('content_type')
    object_id = request.POST.get('object_id')

    if not content_type or not object_id:
        return JsonResponse({'success': False, 'error': 'Missing parameters'})

    try:
        object_id = int(object_id)
        feed_service.mark_feed_item_as_unread(content_type, object_id, request.user)
        return JsonResponse({'success': True})

    except ValueError:
        return JsonResponse({'success': False, 'error': 'Invalid parameters'})


@require_POST
def link_titles(request: HttpRequest):
    try:
        urls = json.loads(request.body).get('urls', [])
    except (AttributeError, json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'titles': {}}, status=400)
    if not isinstance(urls, list):
        return JsonResponse({'titles': {}}, status=400)
    return JsonResponse({'titles': resolve_link_titles(urls, request)})


@login_required
def global_search(request: HttpRequest):
    query = request.GET.get('q', '').strip()

    search_categories = [('post', _('Documents')), ('task', _('Activities')), ('decision', _('Votings')), ('survey', _('Surveys')), ('event', _('Event')), ('citizen', _('Citizens')), ('chat', _('Chat'))]

    # Multi-category selection.
    selected = [c for c in request.GET.getlist('cat') if c in ALL_SEARCH_CATS]
    if request.GET.get('filtered') == '1':
        active_cats = set(selected)
    else:
        active_cats = set(selected) if selected else set(ALL_SEARCH_CATS)

    results = collect_search_results(query, active_cats, request.user)

    return render(request, 'home/search.html', {'query': query, 'results': results, 'active_cats': active_cats, 'all_cats_selected': active_cats == set(ALL_SEARCH_CATS), 'search_categories': search_categories})


@login_required
def haslo(request: HttpRequest):
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # Important!
            messages.success(request, _('Your password has been changed.'))
            return redirect('obywatele:my_profile')
        else:
            messages.error(request, _('You typed something wrong. See what error appeared above and try again.'))
    else:
        form = PasswordChangeForm(request.user)
    return render(request, 'home/haslo.html', {'form': form})


def manifest(request):
    """Serve dynamic PWA manifest JSON"""
    ss = SiteParameters.get()
    if ss.has_brand_derivatives():
        derived_url = settings.MEDIA_URL + 'site_branding/derived/'
        version_q = f'?v={get_branding_version(ss)}'
        favicon_src = derived_url + 'favicon.ico' + version_q
        icon_192_src = derived_url + 'icon-192.png' + version_q
        icon_512_src = derived_url + 'icon-512.png' + version_q
    else:
        favicon_src = '/static/home/images/favicon.ico'
        icon_192_src = '/static/home/images/icon-192.png'
        icon_512_src = '/static/home/images/icon-512.png'

    from site_settings.params import get_param

    site_name = get_param('site_name') or settings.SITE_NAME
    data = {
        'name': site_name,
        'short_name': site_name[:12],
        'start_url': '/',
        'display': 'standalone',
        'orientation': 'any',
        'theme_color': '#375a7f',
        'background_color': '#000',
        "prefer_related_applications": False,
        "related_applications": [],
        # Required by Chrome on Android for FCM push to work reliably when the PWA
        # is installed to the home screen. 103953800507 is Google's fixed sender ID
        # used for the legacy GCM/FCM handshake; it is NOT your Firebase project ID.
        "gcm_sender_id": "103953800507",
        'icons': [
            {'src': favicon_src, 'sizes': "16x16 32x32 48x48", 'type': 'image/x-icon', "purpose": "any"},
            {'src': icon_192_src, 'sizes': "192x192", 'type': 'image/png', "purpose": "any"},
            {'src': icon_512_src, 'sizes': "512x512", 'type': 'image/png', "purpose": "any"},
        ],
    }
    response = JsonResponse(data, json_dumps_params={'ensure_ascii': False})
    # Let browsers revalidate so PWA name/description changes are picked up
    # without an app restart or manual cache clearing.
    response['Cache-Control'] = 'no-cache'
    return response


def firebase_messaging_sw(request):
    """Serve the Firebase Messaging service worker JavaScript file with injected Firebase config"""
    sw_path = os.path.join(settings.BASE_DIR, 'chat', 'static', 'chat', 'js', 'firebase-messaging-sw.js')

    if not os.path.exists(sw_path):
        return HttpResponse("Firebase Messaging Service Worker not found", status=404)

    with open(sw_path, 'r', encoding='utf-8') as f:
        sw_content = f.read()

    # Inject Firebase config from settings, replacing the entire JS object block
    firebase_config = getattr(settings, 'FIREBASE_CONFIG', {})
    config_str = f"const firebaseConfig = {json.dumps(firebase_config)};"
    sw_content = re.sub(r'const\s+firebaseConfig\s*=\s*\{[\s\S]*?\};', config_str, sw_content, count=1)

    response = HttpResponse(sw_content, content_type='application/javascript')
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    response['Service-Worker-Allowed'] = "/"
    return response


def dynamic_settings_js(request: HttpRequest):
    """Serve dynamic JS file with Firebase client config for FCM"""
    firebase_config = getattr(settings, 'FIREBASE_CONFIG', {})
    firebase_vapid_key = getattr(settings, 'FIREBASE_VAPID_KEY', '')
    js_content = f"export const FIREBASE_CONFIG = {json.dumps(firebase_config)};\n"
    js_content += f"export const FIREBASE_VAPID_KEY = {json.dumps(firebase_vapid_key)};\n"
    response = HttpResponse(js_content, content_type='application/javascript')
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response


def _quick_link_data(request):
    title = (request.POST.get('quick_link_title') or '').strip()
    url = (request.POST.get('quick_link_url') or '').strip()

    title_max = QuickLink._meta.get_field('title').max_length
    url_max = QuickLink._meta.get_field('url').max_length
    parsed_url = urlsplit(url)
    is_relative_url = url.startswith('/') and not url.startswith('//')
    is_external_url = parsed_url.scheme in {'http', 'https'} and bool(parsed_url.netloc)
    if not title or not url or len(title) > title_max or len(url) > url_max or not (is_relative_url or is_external_url):
        return None
    return title, url


@never_cache
@login_required
def group_settings(request: HttpRequest) -> HttpResponse:
    if request.method == 'POST' and 'generate_federation_outbound_secret' in request.POST:
        try:
            instance_url = normalize_instance_url(request.POST.get('generate_federation_outbound_secret'))
        except ValueError:
            messages.error(request, _('Invalid instance address.'))
        else:
            room = generate_federation_outbound_secret(instance_url)
            if room is None:
                messages.error(request, _('Invalid instance address.'))
            else:
                messages.success(request, _('Federation secret generated.'))
        return redirect('group_settings')

    if request.method == 'POST' and 'save_federation_inbound_secret' in request.POST:
        try:
            instance_url = normalize_instance_url(request.POST.get('save_federation_inbound_secret'))
        except ValueError:
            messages.error(request, _('Invalid instance address.'))
        else:
            try:
                room = set_federation_inbound_secret(instance_url, request.POST.get('federation_inbound_secret', ''))
            except ValueError:
                messages.error(request, _('Federation secret must contain between 32 and 512 bytes.'))
            else:
                if room is None:
                    messages.error(request, _('Invalid instance address.'))
                else:
                    messages.success(request, _('Federation secret saved.'))
        return redirect('group_settings')

    if request.method == 'POST' and 'add_federated_instance' in request.POST:
        try:
            instance_url = normalize_instance_url(request.POST.get('federated_instance_url'))
            name = discover_instance(instance_url)
        except (ValueError, OSError):
            messages.error(request, _('Could not connect to a valid Wikikracja instance.'))
        else:
            ensure_federated_room(instance_url, name)
            messages.success(request, _('Other group added.'))
        return redirect('group_settings')

    if request.method == 'POST' and 'delete_federated_instance' in request.POST:
        try:
            instance_url = normalize_instance_url(request.POST.get('delete_federated_instance'))
            deactivate_federated_room(instance_url)
            messages.success(request, _('Other group archived.'))
        except ValueError:
            messages.error(request, _('Invalid instance address.'))
        return redirect('group_settings')

    if request.method == 'POST' and 'save_quick_link' in request.POST:
        link_data = _quick_link_data(request)
        if link_data is None:
            messages.error(request, _('Enter a valid title and URL.'))
        else:
            title, url = link_data
            last_link = QuickLink.objects.order_by('-order').first()
            next_order = last_link.order + 1 if last_link else 0
            QuickLink.objects.create(title=title, url=url, order=next_order)
            messages.success(request, _('Link added.'))
        return redirect('group_settings')

    if request.method == 'POST' and 'edit_quick_link' in request.POST:
        link_data = _quick_link_data(request)
        try:
            link = QuickLink.objects.get(id=request.POST.get('edit_quick_link'))
            if link_data is None:
                messages.error(request, _('Enter a valid title and URL.'))
            else:
                link.title, link.url = link_data
                link.save(update_fields=['title', 'url'])
                messages.success(request, _('Link updated.'))
        except QuickLink.DoesNotExist:
            messages.error(request, _("Link doesn't exist."))
        return redirect('group_settings')

    if request.method == 'POST' and 'reorder_quick_links' in request.POST:
        try:
            order_data = json.loads(request.POST.get('order', '[]'))
        except (TypeError, json.JSONDecodeError):
            return JsonResponse({'ok': False, 'error': 'Invalid order data.'}, status=400)
        if not isinstance(order_data, list):
            return JsonResponse({'ok': False, 'error': 'Invalid order data.'}, status=400)
        for index, link_id in enumerate(order_data):
            try:
                link = QuickLink.objects.get(id=int(link_id))
            except (TypeError, ValueError, QuickLink.DoesNotExist):
                continue
            link.order = index
            link.save(update_fields=['order'])
        return JsonResponse({'ok': True})

    if request.method == 'POST' and 'delete_quick_link' in request.POST:
        link_id = request.POST.get('delete_quick_link')
        try:
            link = QuickLink.objects.get(id=link_id)
            link.delete()
            messages.success(request, _('Link deleted.'))
        except QuickLink.DoesNotExist:
            messages.error(request, _("Link doesn't exist."))
        return redirect('group_settings')

    return render(request, 'home/site_admin.html', dashboard_service.get_group_settings_context(request.user))
