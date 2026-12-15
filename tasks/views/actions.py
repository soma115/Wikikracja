from functools import wraps

from django.contrib.auth.decorators import login_required
from django.db import models, transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.signals import task_status_changed
from core.utils import serialize_user_brief

from ..models import Task, TaskEvaluation, TaskVote
from .common import User, _safe_next_url, _task_action_denied
from .lists import TASK_REJECTION_SCORE

HELPERS_POPOVER_LIMIT = 10


def _serialize_user(user):
    return {"id": user.id, **serialize_user_brief(user), "profile_url": reverse("obywatele:obywatele_szczegoly", args=[user.pk])}


def _voters_json(task: Task, value: int) -> dict:
    qs = TaskVote.objects.filter(task=task, value=value).select_related("user", "user__uzytkownik").order_by("updated_at", "id")
    total = qs.count()
    helpers = [_serialize_user(vote.user) for vote in qs[:HELPERS_POPOVER_LIMIT]]
    return {"helpers": helpers, "total": total, "extra": max(0, total - HELPERS_POPOVER_LIMIT), "task_url": reverse("tasks:detail", args=[task.pk])}


@login_required
def task_helpers_json(request: HttpRequest, pk: int) -> JsonResponse:
    task = get_object_or_404(Task, pk=pk)
    return JsonResponse(_voters_json(task, TaskVote.Value.UP))


@login_required
def task_against_json(request: HttpRequest, pk: int) -> JsonResponse:
    task = get_object_or_404(Task, pk=pk)
    return JsonResponse(_voters_json(task, TaskVote.Value.DOWN))


def require_coordinator(action):
    """Shared pre-checks for coordinator-only helper endpoints.

    Resolves the task, verifies request.user is the coordinator and that the
    target user is not the coordinator. On success calls the wrapped view as
    view(request, task, user_id, is_ajax).
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, pk, user_id):
            task = get_object_or_404(Task, pk=pk)
            is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
            if task.assigned_to != request.user:
                if is_ajax:
                    return JsonResponse({"ok": False, "error": "not coordinator"}, status=403)
                return redirect("tasks:detail", pk=pk)
            if task.assigned_to_id == user_id:
                if is_ajax:
                    return JsonResponse({"ok": False, "error": f"cannot {action} coordinator"}, status=400)
                return redirect("tasks:detail", pk=pk)
            return view(request, task, user_id, is_ajax)

        return wrapper

    return decorator


@require_POST
@login_required
@require_coordinator("approve")
def approve_helper(request: HttpRequest, task: Task, user_id: int, is_ajax: bool) -> HttpResponse:
    helper = get_object_or_404(User, pk=user_id)
    if not task.is_user_helper(helper):
        if is_ajax:
            return JsonResponse({"ok": False, "error": "not a helper"}, status=400)
        return redirect("tasks:detail", pk=task.pk)

    task.approve_helper(helper)
    task.sync_realization_phase()
    if is_ajax:
        return JsonResponse({"ok": True, "user_id": helper.id, "approved": True, "phase": task.phase})
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
@require_coordinator("remove")
def remove_helper(request: HttpRequest, task: Task, user_id: int, is_ajax: bool) -> HttpResponse:
    helper = get_object_or_404(User, pk=user_id)
    task.remove_helper(helper)
    task.sync_realization_phase()
    if is_ajax:
        return JsonResponse({"ok": True, "user_id": helper.id, "approved": False, "phase": task.phase})
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
@require_coordinator("approve")
def toggle_helper(request: HttpRequest, task: Task, user_id: int, is_ajax: bool) -> HttpResponse:
    """Coordinator toggle: approve/remove a helper from the team with one switch."""
    helper = get_object_or_404(User, pk=user_id)
    if task.is_user_approved(helper):
        task.remove_helper(helper)
        approved = False
    else:
        if not task.is_user_helper(helper):
            if is_ajax:
                return JsonResponse({"ok": False, "error": "not a helper"}, status=400)
            return redirect("tasks:detail", pk=task.pk)
        task.approve_helper(helper)
        approved = True
    task.sync_realization_phase()

    if is_ajax:
        return JsonResponse({"ok": True, "user_id": helper.id, "approved": approved, "phase": task.phase})
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def take_task(request: HttpRequest, pk: int) -> HttpResponse:
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.is_active:
            return _task_action_denied(request, task, "task is not active")
        if task.assigned_to_id and task.assigned_to_id != request.user.id:
            return _task_action_denied(request, task, "task already has a coordinator")

        task.assigned_to = request.user
        task.save(update_fields=["assigned_to", "updated_at"])
        task.sync_realization_phase()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "assigned_to": _serialize_user(request.user), "is_coordinator": True, "phase": task.phase})
    return redirect(_safe_next_url(request) or "tasks:list")


@require_POST
@login_required
def resign_task(request: HttpRequest, pk: int) -> HttpResponse:
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    next_url = _safe_next_url(request)
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.is_active:
            return _task_action_denied(request, task, "task is not active")
        if task.assigned_to_id != request.user.id:
            if is_ajax:
                return JsonResponse({"ok": False, "error": "not coordinator"}, status=403)
            if next_url:
                return redirect(next_url)
            return redirect("tasks:detail", pk=pk)

        task.assigned_to = None
        task.save(update_fields=["assigned_to", "updated_at"])
        task.sync_realization_phase()

    if is_ajax:
        return JsonResponse({"ok": True, "assigned_to": None, "is_coordinator": False, "in_team": task.is_user_approved(request.user), "phase": task.phase})
    if next_url:
        return redirect(next_url)
    return redirect("tasks:list")


@require_POST
@login_required
def vote_task(request: HttpRequest, pk: int) -> HttpResponse:
    task = get_object_or_404(Task.objects.with_metrics(), pk=pk)
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if not task.is_active:
        return _task_action_denied(request, task, "task is not active")
    try:
        value = int(request.POST.get("value", 0))
    except (ValueError, TypeError):
        value = 0
    if value not in (TaskVote.Value.DOWN, TaskVote.Value.UP):
        if is_ajax:
            return JsonResponse({"error": "invalid value"}, status=400)
        return redirect(_safe_next_url(request) or "tasks:list")

    new_vote = None
    with transaction.atomic():
        vote = TaskVote.objects.filter(task=task, user=request.user).first()
        if vote and vote.value == value:
            vote.delete()
        else:
            if not vote:
                vote = TaskVote(task=task, user=request.user, value=value)
                vote.save()
            else:
                vote.value = value
                vote.save(update_fields=["value", "updated_at"])
            new_vote = value

        # Reject once votes against outnumber votes for by at least one.
        task.refresh_from_db(fields=["status", "updated_at"])
        metrics = (
            Task.objects.filter(pk=task.pk)
            .annotate(votes_score=Coalesce(Sum("votes__value"), 0), votes_up=Count("votes", filter=Q(votes__value=1)), votes_down=Count("votes", filter=Q(votes__value=-1)))
            .values("votes_score", "votes_up", "votes_down", "status")
            .first()
        )
        votes_score = metrics["votes_score"] if metrics else 0
        votes_up = metrics["votes_up"] if metrics else 0
        votes_down = metrics["votes_down"] if metrics else 0
        if votes_score <= TASK_REJECTION_SCORE and task.status != Task.Status.REJECTED:
            previous_status = task.status
            Task.objects.filter(pk=task.pk).update(status=Task.Status.REJECTED, updated_at=models.F("updated_at"))
            task.status = Task.Status.REJECTED
            transaction.on_commit(lambda: task_status_changed.send(sender=Task, task=task, previous_status=previous_status))
        else:
            task.sync_realization_phase()

    if is_ajax:
        return JsonResponse({"vote": new_vote, "votes_score": votes_score, "votes_up": votes_up, "votes_down": votes_down, "phase": task.phase, "status": task.status})
    return redirect(_safe_next_url(request) or "tasks:list")


@require_POST
@login_required
def reopen_task(request: HttpRequest, pk: int) -> HttpResponse:
    next_url = _safe_next_url(request)
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.is_active:
            return redirect(next_url or "tasks:detail", pk=pk)
        if task.created_by_id != request.user.id and task.assigned_to_id != request.user.id:
            return _task_action_denied(request, task, "only the creator or coordinator may reopen a task")

        TaskVote.objects.filter(task=task).delete()
        task.status = Task.Status.ACTIVE
        task.phase = Task.Phase.PROPOSAL
        task.save(update_fields=["status", "phase", "updated_at"])
    return redirect(next_url or "tasks:list")


@require_POST
@login_required
def evaluate_task(request: HttpRequest, pk: int) -> HttpResponse:
    task = get_object_or_404(Task, pk=pk)
    value = request.POST.get("value")
    if value not in (TaskEvaluation.Value.SUCCESS, TaskEvaluation.Value.FAILURE):
        return redirect(_safe_next_url(request) or "tasks:list")

    evaluation = TaskEvaluation.objects.filter(task=task, user=request.user).first()
    if evaluation and evaluation.value == value:
        evaluation.delete()
    else:
        if not evaluation:
            evaluation = TaskEvaluation(task=task, user=request.user, value=value)
            evaluation.save()
        else:
            evaluation.value = value
            evaluation.save(update_fields=["value", "updated_at"])
    return redirect(_safe_next_url(request) or "tasks:list")
