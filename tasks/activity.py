from collections import defaultdict

from django.utils.translation import gettext_lazy as _

from .models import Task


def get_task_status_label(task):
    """Return the workflow label shown for a task outside its detail view."""
    if not task.is_active:
        return task.get_status_display()
    if task.phase == Task.Phase.REALIZATION:
        return _("In progress")
    return _("Awaiting")


def get_active_coordinated_tasks_by_user_ids(user_ids):
    """Return active coordinated tasks grouped by coordinator ID in one query."""
    user_ids = set(user_ids)
    if not user_ids:
        return {}

    tasks_by_user = defaultdict(list)
    tasks = (
        Task.objects.with_metrics()
        .filter(assigned_to_id__in=user_ids, status=Task.Status.ACTIVE)
        .only('id', 'title', 'assigned_to_id')
        .order_by('-votes_score', '-votes_up', 'assigned_to_id', 'created_at', 'id')
    )
    for task in tasks:
        tasks_by_user[task.assigned_to_id].append(task)
    return {user_id: user_tasks[:3] for user_id, user_tasks in tasks_by_user.items()}
