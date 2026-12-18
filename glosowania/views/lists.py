from datetime import datetime, timedelta
from datetime import time as datetime_time
from urllib.parse import quote_plus

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpRequest
from django.shortcuts import render
from django.utils import timezone

from chat.room_repository import ChatRoomRepository
from core.utils import default_toolbar_views, normalize_sort_order
from glosowania.models import Decyzja, author_signed_exists
from site_settings.models import SiteParameters


def _apply_sort(queryset, sort, order='desc'):
    """Zastosuj sortowanie po dacie do querysetu Decyzja."""
    return queryset if sort == 'none' else queryset.order_by('pk' if order == 'asc' else '-pk')


def _glosowania_toolbar_data():
    """Generate view toggle data for the shared toolbar template."""
    return [], default_toolbar_views()


def _sort_context(request):
    return normalize_sort_order(request.GET, ('date', 'none'))


def _countdown_end(value):
    """Return a timezone-aware local midnight for a date-based deadline."""
    if not value:
        return None
    return timezone.make_aware(datetime.combine(value, datetime_time.min), timezone.get_current_timezone())


def _status_list_queryset(params, status, *, author_signed=False):
    """Return the filtered and ordered queryset shared by status lists and detail navigation."""
    sort, order = normalize_sort_order(params, ('date', 'none'))
    qs = Decyzja.objects.filter(status=status)
    search_query = params.get('q', '').strip()
    if search_query:
        qs = qs.filter(Q(title__icontains=search_query) | Q(tresc__icontains=search_query) | Q(uzasadnienie__icontains=search_query))
    if author_signed:
        qs = qs.annotate(_signed=author_signed_exists()).filter(_signed=True)
    return _apply_sort(qs, sort, order)


def _status_list(request: HttpRequest, status, *, author_signed=False, pulse=False):
    """Shared list view for a single Decyzja status.

    - author_signed: keep only proposals signed by their author (discussion/referendum)
    - pulse: annotate each item with chat_room_pulse_class for the current user
    """
    sort, order = _sort_context(request)
    search_query = request.GET.get('q', '').strip()
    toolbar_sort_items, toolbar_views = _glosowania_toolbar_data()
    if search_query:
        encoded_query = quote_plus(search_query)
        for item in toolbar_sort_items:
            separator = '&' if '?' in item['url'] else '?'
            item['url'] += f'{separator}q={encoded_query}'
    votings = list(_status_list_queryset(request.GET, status, author_signed=author_signed))
    unread_counts = ChatRoomRepository(request.user).get_unread_message_counts_for_rooms_sync([voting.chat_room_id for voting in votings])
    parameters = SiteParameters.get() if status == Decyzja.Status.PROPOSITION else None
    for voting in votings:
        voting.chat_unread_count = unread_counts.get(voting.chat_room_id, 0)
        voting.countdown_end = None
        if status == Decyzja.Status.PROPOSITION and voting.data_powstania:
            deadline = voting.data_powstania + timedelta(days=parameters.czas_na_zebranie_podpisow + 1)
            voting.countdown_end = _countdown_end(deadline)
        elif status == Decyzja.Status.DISCUSSION:
            voting.countdown_end = _countdown_end(voting.data_referendum_start)
        elif status == Decyzja.Status.REFERENDUM and voting.data_referendum_stop:
            voting.countdown_end = _countdown_end(voting.data_referendum_stop + timedelta(days=1))
        if pulse:
            voting.chat_room_pulse_class = "tw-chat-room-pulse" if voting.chat_unread_count else ""
    return render(
        request,
        'glosowania/list.html',
        {
            'votings': votings,
            'current_sort': sort,
            'current_order': order,
            'toolbar_sort_items': toolbar_sort_items,
            'toolbar_views': toolbar_views,
            'search_query': search_query,
            'detail_query': request.GET.urlencode(),
        },
    )


@login_required
def proposition(request: HttpRequest):
    return _status_list(request, Decyzja.Status.PROPOSITION, pulse=True)


@login_required
def discussion(request: HttpRequest):
    return _status_list(request, Decyzja.Status.DISCUSSION, author_signed=True, pulse=True)


@login_required
def referendum(request: HttpRequest):
    return _status_list(request, Decyzja.Status.REFERENDUM, author_signed=True, pulse=True)


@login_required
def rejected(request: HttpRequest):
    return _status_list(request, Decyzja.Status.REJECTED)


@login_required
def approved(request: HttpRequest):
    return _status_list(request, Decyzja.Status.APPROVED)
