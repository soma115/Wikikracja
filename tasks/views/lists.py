import math
from urllib.parse import quote_plus

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.urls import reverse
from django.utils.translation import gettext_lazy
from django.views.generic import TemplateView

from chat.room_repository import ChatRoomRepository
from core.utils import default_toolbar_views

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


def _task_tab_counts(user, categories, search_query=''):
    """Return counts for the task list tabs using the same filters as the list."""
    qs = Task.objects.with_metrics()
    if categories:
        qs = qs.filter(category__slug__in=categories)
    if search_query:
        qs = qs.filter(Q(title__icontains=search_query) | Q(description__icontains=search_query))

    supported = TaskVote.objects.filter(user=user, value=TaskVote.Value.UP).values('task_id')
    return {
        'mine': qs.filter(status=Task.Status.ACTIVE).filter(Q(assigned_to=user) | Q(pk__in=supported)).distinct().count(),
        'awaiting': qs.filter(status=Task.Status.ACTIVE, phase=Task.Phase.PROPOSAL).count(),
        'active': qs.filter(status=Task.Status.ACTIVE, phase=Task.Phase.REALIZATION).count(),
        'finished': qs.filter(Q(status__in=(Task.Status.COMPLETED, Task.Status.CANCELLED), votes_score__gt=TASK_REJECTION_SCORE) | Q(votes_score__lte=TASK_REJECTION_SCORE)).count(),
    }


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


def _task_toolbar_data(sort, order, tab, categories, search_query=''):
    """Generate sort and view toggle data for the shared toolbar template."""
    labels = {"date": gettext_lazy("Date")}
    icons = {"date": "clock"}
    params = []
    if tab:
        params.append(f"tab={tab}")
    for c in categories:
        params.append(f"category={c}")
    base_qs = "&".join(params)
    if search_query:
        base_qs = f"{base_qs}&q={quote_plus(search_query)}" if base_qs else f"q={quote_plus(search_query)}"

    sort_items = []
    for s in ("date",):
        state = order if sort == s else 'none'
        next_state = 'asc' if state == 'none' else 'desc' if state == 'asc' else 'none'
        query = f"sort={s}&order={next_state}" if next_state != 'none' else 'sort=none'
        if base_qs:
            query = base_qs + "&" + query
        url = reverse("tasks:list") + "?" + query
        icon = "up" if state == "asc" else "down" if state == "desc" else None
        sort_items.append({"url": url, "label": str(labels[s]), "active": state != 'none', "state": state, "pre_icon": icons[s], "icon": icon})

    views = default_toolbar_views()
    return sort_items, views


class TaskListView(LoginRequiredMixin, TemplateView):
    template_name = "tasks/task_list.html"

    def get_template_names(self):
        if self.request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return ["tasks/_task_list_partial.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sort, order, tab, categories = _task_sort_context(self.request)
        search_query = self.request.GET.get('q', '').strip()
        user = self.request.user

        qs = _task_list_queryset(user, categories, sort, order, search_query)
        room_repository = ChatRoomRepository(user)
        pulse_room_ids = room_repository.get_unseen_room_ids_sync()

        # Szablon renderuje wyłącznie aktywną zakładkę — budujemy tylko jej listy.
        lists = {}
        if tab == "mine":
            # pk__in zamiast joina na votes: filtr relacji nie może zawęzić agregatów with_metrics().
            supported = TaskVote.objects.filter(user=user, value=TaskVote.Value.UP).values("task_id")
            mine = _prepare_task_cards(list(qs.filter(Q(assigned_to=user) | Q(pk__in=supported), status=Task.Status.ACTIVE)), pulse_room_ids)
            lists = {"my_tasks_own": [t for t in mine if t.assigned_to_id == user.id], "my_tasks_supporting": [t for t in mine if t.assigned_to_id != user.id]}
        elif tab == "awaiting":
            lists["awaiting_tasks"] = _prepare_task_cards(list(qs.filter(status=Task.Status.ACTIVE, phase=Task.Phase.PROPOSAL)), pulse_room_ids, _priority_map(active=True))
        elif tab == "active":
            lists["active_tasks"] = _prepare_task_cards(list(qs.filter(status=Task.Status.ACTIVE, phase=Task.Phase.REALIZATION)), pulse_room_ids, _priority_map(active=True))
        else:  # finished
            priority_map = _priority_map(active=False)
            lists["finished_completed"] = _prepare_task_cards(list(qs.filter(status=Task.Status.COMPLETED, votes_score__gt=TASK_REJECTION_SCORE)), pulse_room_ids, priority_map)
            lists["finished_cancelled"] = _prepare_task_cards(list(qs.filter(status=Task.Status.CANCELLED, votes_score__gt=TASK_REJECTION_SCORE)), pulse_room_ids, priority_map)
            rejected = _prepare_task_cards(list(qs.filter(votes_score__lte=TASK_REJECTION_SCORE)), pulse_room_ids)
            for task in rejected:
                task.priority_label = PRIORITY_LABELS["rejected"]
                task.priority_category = "rejected"
            lists["finished_rejected"] = rejected

        displayed_tasks = [task for task_list in lists.values() for task in task_list]
        unread_counts = room_repository.get_unread_message_counts_for_rooms_sync([task.chat_room_id for task in displayed_tasks])
        for task in displayed_tasks:
            task.chat_unread_count = unread_counts.get(task.chat_room_id, 0)

        sort_items, views = _task_toolbar_data(sort, order, tab, categories, search_query)
        context.update(
            {
                **lists,
                "current_tab": tab,
                "current_sort": sort,
                "current_order": order,
                "current_categories": categories,
                "search_query": search_query,
                "task_counts": _task_tab_counts(user, categories, search_query),
                "category_list": list(Category.objects.values("id", "slug", "name", "description", "order", "is_protected")),
                "toolbar_sort_items": sort_items,
                "toolbar_views": views,
                "detail_query": self.request.GET.urlencode(),
            }
        )
        return context


class TaskHelpView(LoginRequiredMixin, TaskFilterContextMixin, TemplateView):
    template_name = "tasks/task_help.html"
