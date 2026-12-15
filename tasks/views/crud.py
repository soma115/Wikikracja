from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, UpdateView

from chat.i18n import get_translations as get_chat_translations
from chat.room_repository import ChatRoomRepository
from core.utils import build_detail_navigation

from ..activity import get_task_status_label
from ..forms import TaskForm, TaskMetadataForm, TaskNotesForm, TaskStatusForm
from ..models import Category, Task, TaskVote
from .common import _task_sort_context
from .lists import TASK_REJECTION_SCORE, _priority_map, _task_list_queryset, _task_tab_counts


class CategoryContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category_list"] = list(Category.objects.values("id", "slug", "name", "description"))
        return context


class TaskCreateView(CategoryContextMixin, LoginRequiredMixin, CreateView):
    model = Task
    form_class = TaskForm
    template_name = "tasks/task_form.html"
    success_url = reverse_lazy("tasks:list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        form.instance.assigned_to = self.request.user
        form.instance.team_mode = True
        response = super().form_valid(form)
        TaskVote.objects.get_or_create(task=self.object, user=self.request.user, defaults={"value": TaskVote.Value.UP})
        return response


class TaskDetailView(LoginRequiredMixin, DetailView):
    model = Task
    template_name = "tasks/task_detail.html"
    context_object_name = "task"

    def get_queryset(self):
        return Task.objects.with_metrics().select_related('created_by', 'created_by__uzytkownik', 'assigned_to', 'assigned_to__uzytkownik', 'category', 'chat_room')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        task = context["task"]
        priority_map = _priority_map(active=task.is_active)
        current_label, current_category = priority_map.get(task.id, (None, None))
        task.priority_label = current_label or task.get_status_display()
        task.priority_category = current_category
        helping_votes = list(TaskVote.objects.filter(task=task, value=TaskVote.Value.UP).select_related("user", "user__uzytkownik").order_by("updated_at", "id"))
        approved_ids = set(task.approved_helpers.values_list("id", flat=True))
        for hv in helping_votes:
            hv.is_coordinator = hv.user_id == task.assigned_to_id
            hv.is_approved = hv.is_coordinator or hv.user_id in approved_ids
            hv.is_me = hv.user_id == self.request.user.id
        helping_votes.sort(key=lambda hv: (0 if hv.is_coordinator else 1, hv.updated_at, hv.id))
        context["helping_votes"] = helping_votes
        context["against_votes"] = TaskVote.objects.filter(task=task, value=TaskVote.Value.DOWN).select_related("user", "user__uzytkownik").order_by("updated_at", "id")
        context["is_coordinator"] = self.request.user.is_authenticated and task.assigned_to == self.request.user
        if self.request.user.is_authenticated:
            vote = TaskVote.objects.filter(task=task, user=self.request.user).first()
            context["user_vote_value"] = vote.value if vote else None

            task.chat_unread_count = ChatRoomRepository(self.request.user).get_unread_message_counts_for_rooms_sync([task.chat_room_id]).get(task.chat_room_id, 0)
            task.chat_room_pulse_class = "tw-chat-room-pulse" if task.chat_unread_count else ""
            context["can_post_in_chat"] = task.can_user_post(self.request.user)
        else:
            context["can_post_in_chat"] = False
        context["task"] = task
        context["task_status_label"] = get_task_status_label(task)
        context["team_size"] = task.get_team_size()
        context["required_team_size"] = task.required_people or 1
        context["realization_vote_threshold"] = Task.REALIZATION_VOTE_THRESHOLD
        context["can_manage_subtasks"] = task.can_manage_subtasks(self.request.user)
        context["can_edit_notes"] = task.can_edit_notes(self.request.user)
        context["subtask_roots"] = task.subtasks.filter(parent__isnull=True).prefetch_related("children")
        sort, order, tab, categories = _task_sort_context(self.request)
        search_query = self.request.GET.get("q", "").strip()
        navigation_queryset = _task_list_queryset(self.request.user, categories, sort, order, search_query)
        if tab == "mine":
            supported = TaskVote.objects.filter(user=self.request.user, value=TaskVote.Value.UP).values("task_id")
            navigation_queryset = navigation_queryset.filter(Q(assigned_to=self.request.user) | Q(pk__in=supported), status=Task.Status.ACTIVE).distinct()
        elif tab == "awaiting":
            navigation_queryset = navigation_queryset.filter(status=Task.Status.ACTIVE, phase=Task.Phase.PROPOSAL)
        elif tab == "active":
            navigation_queryset = navigation_queryset.filter(status=Task.Status.ACTIVE, phase=Task.Phase.REALIZATION)
        else:
            navigation_queryset = navigation_queryset.filter(
                Q(status=Task.Status.COMPLETED, votes_score__gt=TASK_REJECTION_SCORE) | Q(status=Task.Status.CANCELLED, votes_score__gt=TASK_REJECTION_SCORE) | Q(votes_score__lte=TASK_REJECTION_SCORE)
            )
        context.update({"current_tab": tab, "current_sort": sort, "current_order": order, "current_categories": categories, "task_counts": _task_tab_counts(self.request.user, categories, search_query)})
        context.update(build_detail_navigation(self.request, navigation_queryset, task.pk, "tasks:detail"))
        context["MESSAGE_MAX_LENGTH"] = settings.MESSAGE_MAX_LENGTH
        context["ec_translations"] = get_chat_translations()
        return context


class TaskEditView(CategoryContextMixin, LoginRequiredMixin, UpdateView):
    model = Task
    form_class = TaskForm
    template_name = "tasks/task_form.html"

    def dispatch(self, request, *args, **kwargs):
        task = self.get_object()
        if not task.can_edit_notes(request.user):
            return redirect("tasks:detail", pk=task.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        if self.object.assigned_to_id != self.request.user.id:
            return TaskNotesForm
        if self.object.phase == Task.Phase.REALIZATION:
            return TaskMetadataForm
        return super().get_form_class()

    def form_valid(self, form):
        response = super().form_valid(form)
        self.object.sync_realization_phase()
        messages.success(self.request, gettext_lazy("Saved."))
        return response

    def get_success_url(self):
        return reverse_lazy("tasks:detail", kwargs={"pk": self.object.pk})


class TaskCloseView(LoginRequiredMixin, UpdateView):
    model = Task
    form_class = TaskStatusForm
    template_name = "tasks/task_close.html"

    def dispatch(self, request, *args, **kwargs):
        task = self.get_object()
        if task.assigned_to != request.user or not task.is_active:
            return redirect("tasks:detail", pk=task.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        return reverse_lazy("tasks:detail", kwargs={"pk": self.object.pk})


@require_POST
@login_required
def delete_task(request: HttpRequest, pk: int) -> HttpResponse:
    task = get_object_or_404(Task, pk=pk)
    if task.created_by != request.user:
        return redirect("tasks:detail", pk=pk)

    if task.status == Task.Status.COMPLETED:
        return redirect("tasks:detail", pk=pk)

    task.delete()
    return redirect("tasks:list")
