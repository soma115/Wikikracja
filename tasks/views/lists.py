import math

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import QueryDict
from django.urls import reverse
from django.utils.translation import gettext_lazy
from django.views.generic import TemplateView

from chat.room_repository import ChatRoomRepository
from core.utils import default_toolbar_views, query_fields, toolbar_sort_items

from ..models import Category, Task, TaskVote
from .common import _task_sort_context


class TaskFilterContextMixin:
    """Mixin zapewniający menu zadań stan filtrów (sort/order/category)."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sort, order, tab, categories = _task_sort_context(self.request)
        context.update(
            {
                "current_tab": "",  # help/stats nie mają listy zakładek
                "current_sort": sort,
                "current_order": order,
                "current_categories": categories,
            }
        )
        return context


PRIORITY_LABELS = {"critical": gettext_lazy("Critical"), "important": gettext_lazy("Important"), "beneficial": gettext_lazy("Beneficial"), "rejected": gettext_lazy("Rejected")}


# 'Poparcie' (score) = liczba helpers (votes_up), nie netto. Głosy sprzeciwu
# są osobnym sygnałem blokującym (votes_score <= TASK_REJECTION_SCORE), nie obniżają
# rankingu helpers.
TASK_SORT_FIELDS = {"date": "created_at", "score": "votes_up", "buzz": "chat_msg_count"}


# Klucze wtórne = kanoniczna kolejność, jaką zachowywał stabilny sorted() przy remisach.
TASK_SORT_TIEBREAK = ("-votes_score", "-updated_at")


TASK_PRIORITY_ORDERING = ("-votes_up", "created_at", "id")


TASK_REJECTION_SCORE = -1


def _task_list_queryset(user, categories, sort, order, search_query=''):
    """Annotated task queryset for the list view, with category filter and display sort."""
    qs = Task.objects.with_metrics().with_chat_count().with_user_vote(user).select_related("category", "assigned_to", "assigned_to__uzytkownik", "chat_room")
    if categories:
        qs = qs.filter(category__slug__in=categories)
    if search_query:
        qs = qs.filter(Q(title__icontains=search_query) | Q(description__icontains=search_query))
    if sort == 'none':
        return qs.order_by(*TASK_PRIORITY_ORDERING)
    direction = "-" if order == "desc" else ""
    return qs.order_by(direction + TASK_SORT_FIELDS[sort], *TASK_SORT_TIEBREAK)


def _task_tab_queryset(qs, user, tab):
    if tab == 'mine':
        # A join to votes here would narrow the aggregates in with_metrics().
        supported = TaskVote.objects.filter(user=user, value=TaskVote.Value.UP).values('task_id')
        return qs.filter(Q(assigned_to=user) | Q(pk__in=supported), status=Task.Status.ACTIVE)
    if tab == 'awaiting':
        return qs.filter(status=Task.Status.ACTIVE, phase=Task.Phase.PROPOSAL)
    if tab == 'active':
        return qs.filter(status=Task.Status.ACTIVE, phase=Task.Phase.REALIZATION)
    return qs.filter(Q(status__in=(Task.Status.COMPLETED, Task.Status.CANCELLED), votes_score__gt=TASK_REJECTION_SCORE) | Q(votes_score__lte=TASK_REJECTION_SCORE))


def _task_sections(qs, user, tab):
    """Group sorted tasks in the order used by both cards and detail navigation."""
    tasks = list(_task_tab_queryset(qs, user, tab))
    if tab == 'mine':
        return {'my_tasks_own': [task for task in tasks if task.assigned_to_id == user.id], 'my_tasks_supporting': [task for task in tasks if task.assigned_to_id != user.id]}
    if tab == 'awaiting':
        return {'awaiting_tasks': tasks}
    if tab == 'active':
        return {'active_tasks': tasks}

    sections = {'finished_completed': [], 'finished_cancelled': [], 'finished_rejected': []}
    for task in tasks:
        if task.votes_score <= TASK_REJECTION_SCORE:
            sections['finished_rejected'].append(task)
        elif task.status == Task.Status.COMPLETED:
            sections['finished_completed'].append(task)
        else:
            sections['finished_cancelled'].append(task)
    return sections


def _task_tab_counts(user, categories, search_query=''):
    """Return counts for the task list tabs using the same filters as the list."""
    qs = Task.objects.with_metrics()
    if categories:
        qs = qs.filter(category__slug__in=categories)
    if search_query:
        qs = qs.filter(Q(title__icontains=search_query) | Q(description__icontains=search_query))

    return {tab: _task_tab_queryset(qs, user, tab).count() for tab in ('mine', 'awaiting', 'active', 'finished')}


def _compute_priority_map(task_ids):
    """Return labels for task IDs in canonical order."""
    result = {}
    total = len(task_ids)
    if not total:
        return result
    critical_limit = max(1, math.ceil(total * 0.2))
    important_limit = critical_limit + math.ceil(total * 0.3)
    for idx, task_id in enumerate(task_ids):
        category = "critical" if idx < critical_limit else "important" if idx < important_limit else "beneficial"
        result[task_id] = (PRIORITY_LABELS[category], category)
    return result


def _priority_map(active: bool):
    """Priority mapa dla świata aktywnych albo zakończonych zadań.

    Liczona na zbiorze niefiltrowanym (przed filtrem kategorii) — progi
    percentylowe muszą dotyczyć wszystkich zadań, nie tylko wyświetlanych.
    """
    qs = Task.objects.with_metrics()
    if active:
        qs = qs.filter(status=Task.Status.ACTIVE)
    else:
        qs = qs.filter(status__in=(Task.Status.COMPLETED, Task.Status.CANCELLED))
    task_ids = list(qs.order_by(*TASK_PRIORITY_ORDERING).values_list("id", flat=True))
    return _compute_priority_map(task_ids)


def _prepare_task_cards(tasks, pulse_room_ids, priority_map=None):
    """Attach per-request display attributes for priority and chat pulse."""
    for task in tasks:
        task.priority_label, task.priority_category = priority_map.get(task.id, (None, None)) if priority_map else (None, None)
        task.chat_room_pulse_class = "tw-chat-room-pulse" if task.chat_room_id in pulse_room_ids else ""
    return tasks


class TaskListView(LoginRequiredMixin, TemplateView):
    template_name = "tasks/task_list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sort, order, tab, categories = _task_sort_context(self.request)
        search_query = self.request.GET.get('q', '').strip()
        user = self.request.user

        qs = _task_list_queryset(user, categories, sort, order, search_query)
        sections = _task_sections(qs, user, tab)
        displayed_tasks = [task for tasks in sections.values() for task in tasks]
        room_repository = ChatRoomRepository(user)
        pulse_room_ids = room_repository.get_unseen_room_ids_sync()
        priority_map = _priority_map(active=tab != 'finished') if tab != 'mine' else None
        _prepare_task_cards(displayed_tasks, pulse_room_ids, priority_map)
        for task in sections.get('finished_rejected', ()):
            task.priority_label = PRIORITY_LABELS['rejected']
            task.priority_category = 'rejected'

        unread_counts = room_repository.get_unread_message_counts_for_rooms_sync([task.chat_room_id for task in displayed_tasks])
        for task in displayed_tasks:
            task.chat_unread_count = unread_counts.get(task.chat_room_id, 0)

        params = QueryDict(mutable=True)
        params['tab'] = tab
        params.setlist('category', categories)
        if search_query:
            params['q'] = search_query
        context.update(
            {
                **sections,
                "task_sections": {section: tasks for section, tasks in sections.items() if tasks},
                "current_tab": tab,
                "current_sort": sort,
                "current_order": order,
                "current_categories": categories,
                "category_filter_fields": query_fields(self.request.GET, ('tab', 'sort', 'order', 'q')),
                "search_query": search_query,
                "task_counts": _task_tab_counts(user, categories, search_query),
                "category_list": list(Category.objects.values("id", "slug", "name", "description", "order", "is_protected")),
                "toolbar_sort_items": toolbar_sort_items(reverse("tasks:list"), params, sort, order, (('date', gettext_lazy("Date"), 'clock'),)),
                "toolbar_views": default_toolbar_views(),
                "detail_query": self.request.GET.urlencode(),
            }
        )
        return context


class TaskHelpView(LoginRequiredMixin, TaskFilterContextMixin, TemplateView):
    template_name = "tasks/task_help.html"
