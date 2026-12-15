import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Max
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from ..models import Task, TaskSubtask
from .common import _safe_next_url, _task_action_denied


def _normalize_subtask_orders(task, parent_id):
    siblings = TaskSubtask.objects.filter(task=task, parent_id=parent_id).order_by("order", "pk")
    for order, subtask in enumerate(siblings):
        if subtask.order != order:
            TaskSubtask.objects.filter(pk=subtask.pk).update(order=order)


@require_POST
@login_required
def add_subtask(request: HttpRequest, pk: int) -> HttpResponse:
    title = request.POST.get("title", "").strip()
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return _task_action_denied(request, task)
        if not title or len(title) > 240:
            messages.error(request, gettext_lazy("Enter a task title of at most 240 characters."))
            return redirect("tasks:detail", pk=task.pk)

        max_order = task.subtasks.filter(parent__isnull=True).aggregate(max_order=Max("order"))["max_order"]
        TaskSubtask.objects.create(task=task, title=title, order=(max_order + 1) if max_order is not None else 0)
        task.save(update_fields=["updated_at"])
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def edit_subtask(request: HttpRequest, pk: int, subtask_pk: int) -> HttpResponse:
    title = request.POST.get("title", "").strip()
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return _task_action_denied(request, task)
        if not title or len(title) > 240:
            messages.error(request, gettext_lazy("Enter a task title of at most 240 characters."))
            return redirect("tasks:detail", pk=task.pk)

        subtask = get_object_or_404(TaskSubtask.objects.select_for_update(), pk=subtask_pk, task=task)
        subtask.title = title
        subtask.save(update_fields=["title"])
        task.save(update_fields=["updated_at"])
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def toggle_subtask(request: HttpRequest, pk: int, subtask_pk: int) -> HttpResponse:
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return _task_action_denied(request, task)

        subtask = get_object_or_404(TaskSubtask.objects.select_for_update(), pk=subtask_pk, task=task)
        subtask.is_completed = not subtask.is_completed
        subtask.save(update_fields=["is_completed"])
        updated = {subtask.pk: subtask}
        if subtask.parent_id:
            parent = get_object_or_404(TaskSubtask.objects.select_for_update(), pk=subtask.parent_id, task=task)
            parent.is_completed = not parent.children.filter(is_completed=False).exists()
            parent.save(update_fields=["is_completed"])
            updated[parent.pk] = parent
        else:
            children = list(subtask.children.select_for_update())
            for child in children:
                child.is_completed = subtask.is_completed
                child.save(update_fields=["is_completed"])
                updated[child.pk] = child
        task.save(update_fields=["updated_at"])

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "states": [{"id": item.pk, "is_completed": item.is_completed} for item in updated.values()]})
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def delete_subtask(request: HttpRequest, pk: int, subtask_pk: int) -> HttpResponse:
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return _task_action_denied(request, task)

        subtask = get_object_or_404(TaskSubtask.objects.select_for_update(), pk=subtask_pk, task=task)
        if subtask.children.exists():
            messages.error(request, gettext_lazy("Move or remove this task's nested tasks before deleting it."))
            return redirect("tasks:detail", pk=task.pk)
        subtask.delete()
        task.save(update_fields=["updated_at"])
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def move_subtask(request: HttpRequest, pk: int, subtask_pk: int, direction: str) -> HttpResponse:
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user) or direction not in ("up", "down"):
            return _task_action_denied(request, task)

        current = get_object_or_404(TaskSubtask.objects.select_for_update(), pk=subtask_pk, task=task)
        subtasks = list(TaskSubtask.objects.select_for_update().filter(task=task, parent_id=current.parent_id))
        index = next((i for i, item in enumerate(subtasks) if item.pk == current.pk), None)
        if index is None:
            return _task_action_denied(request, task)
        target = index - 1 if direction == "up" else index + 1
        if 0 <= target < len(subtasks):
            subtasks[index], subtasks[target] = subtasks[target], subtasks[index]
            for order, item in enumerate(subtasks):
                TaskSubtask.objects.filter(pk=item.pk, task=task).update(order=order)
            task.save(update_fields=["updated_at"])
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def indent_subtask(request: HttpRequest, pk: int, subtask_pk: int) -> HttpResponse:
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return _task_action_denied(request, task)

        roots = list(TaskSubtask.objects.select_for_update().filter(task=task, parent__isnull=True))
        index = next((i for i, item in enumerate(roots) if item.pk == subtask_pk), None)
        if index is None or index == 0:
            return _task_action_denied(request, task)

        subtask = roots[index]
        if subtask.children.exists():
            messages.error(request, gettext_lazy("Move this task's nested tasks before nesting it."))
            return redirect("tasks:detail", pk=task.pk)

        parent = roots[index - 1]
        next_order = parent.children.aggregate(max_order=Max("order"))["max_order"]
        subtask.parent = parent
        subtask.order = (next_order + 1) if next_order is not None else 0
        subtask.save(update_fields=["parent", "order"])
        _normalize_subtask_orders(task, None)
        task.save(update_fields=["updated_at"])
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def outdent_subtask(request: HttpRequest, pk: int, subtask_pk: int) -> HttpResponse:
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return _task_action_denied(request, task)

        subtask = get_object_or_404(TaskSubtask.objects.select_for_update(), pk=subtask_pk, task=task)
        if not subtask.parent_id:
            return _task_action_denied(request, task)

        parent_id = subtask.parent_id
        roots = list(TaskSubtask.objects.select_for_update().filter(task=task, parent__isnull=True))
        parent_index = next((i for i, item in enumerate(roots) if item.pk == parent_id), None)
        if parent_index is None:
            return _task_action_denied(request, task)

        subtask.parent = None
        roots.insert(parent_index + 1, subtask)
        for order, item in enumerate(roots):
            item_order = order
            if item.pk == subtask.pk:
                item.order = item_order
                item.save(update_fields=["parent", "order"])
            elif item.order != item_order:
                TaskSubtask.objects.filter(pk=item.pk).update(order=item_order)
        _normalize_subtask_orders(task, parent_id)
        task.save(update_fields=["updated_at"])
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


@require_POST
@login_required
def reorder_subtasks(request: HttpRequest, pk: int) -> JsonResponse:
    try:
        items = json.loads(request.body)
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ValueError
        if any(set(item) != {"id", "parent_id", "order"} for item in items):
            raise ValueError
        item_ids = [item["id"] for item in items]
        parent_ids = [item["parent_id"] for item in items]
        orders = [item["order"] for item in items]
        if any(type(value) is not int for value in item_ids + orders):
            raise ValueError
        if any(parent_id is not None and type(parent_id) is not int for parent_id in parent_ids):
            raise ValueError
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "invalid order"}, status=400)

    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if not task.can_manage_subtasks(request.user):
            return JsonResponse({"ok": False, "error": "not allowed"}, status=403)
        subtasks = list(TaskSubtask.objects.select_for_update().filter(task=task))
        subtasks_by_id = {subtask.pk: subtask for subtask in subtasks}
        if len(item_ids) != len(subtasks_by_id) or set(item_ids) != set(subtasks_by_id):
            return JsonResponse({"ok": False, "error": "invalid order"}, status=400)

        items_by_id = {item["id"]: item for item in items}
        sibling_orders = {}
        for item in items:
            item_id, parent_id, order = item["id"], item["parent_id"], item["order"]
            if parent_id is not None:
                parent = items_by_id.get(parent_id)
                if parent is None or parent_id == item_id or parent["parent_id"] is not None:
                    return JsonResponse({"ok": False, "error": "invalid hierarchy"}, status=400)
            sibling_orders.setdefault(parent_id, []).append(order)

        if any(sorted(orders) != list(range(len(orders))) for orders in sibling_orders.values()):
            return JsonResponse({"ok": False, "error": "invalid order"}, status=400)

        for item in items:
            subtask = subtasks_by_id[item["id"]]
            subtask.parent_id = item["parent_id"]
            subtask.order = item["order"]
        TaskSubtask.objects.bulk_update(subtasks, ("parent", "order"))
        task.save(update_fields=["updated_at"])
    return JsonResponse({"ok": True})
