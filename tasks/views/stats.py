from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from core.utils import user_display_name

from ..models import Task
from .lists import TaskFilterContextMixin


def _coordinator_ranking():
    statuses = (Task.Status.COMPLETED, Task.Status.CANCELLED, Task.Status.REJECTED)
    coordinators = {}
    closed_tasks = Task.objects.filter(status__in=statuses, assigned_to__isnull=False).with_metrics().select_related("assigned_to", "assigned_to__uzytkownik")
    for task in closed_tasks:
        coordinator_id = task.assigned_to_id
        row = coordinators.setdefault(
            coordinator_id,
            {
                "coordinator": task.assigned_to,
                "total_closed": 0,
                "successful_outcomes": 0,
                "outcomes": {status: {"total": 0, "success": 0, "failure": 0, "mixed": 0, "no_evaluations": 0} for status in statuses},
            },
        )
        outcome = row["outcomes"][task.status]
        row["total_closed"] += 1
        outcome["total"] += 1

        success = task.eval_success or 0
        failure = task.eval_failure or 0
        if success > failure:
            row["successful_outcomes"] += 1
            outcome["success"] += 1
        elif failure > success:
            outcome["failure"] += 1
        elif success:
            outcome["mixed"] += 1
        else:
            outcome["no_evaluations"] += 1

    return sorted(coordinators.values(), key=lambda row: (-row["successful_outcomes"], -row["total_closed"], user_display_name(row["coordinator"]).casefold(), row["coordinator"].pk))


class TaskStatsView(LoginRequiredMixin, TaskFilterContextMixin, TemplateView):
    template_name = "tasks/task_stats.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from datetime import timedelta

        from django.utils import timezone

        completed_tasks = Task.objects.filter(status=Task.Status.COMPLETED).with_metrics()

        total_completed = completed_tasks.count()

        success_count = sum(1 for t in completed_tasks if (t.eval_success or 0) > (t.eval_failure or 0))
        failure_count = sum(1 for t in completed_tasks if (t.eval_failure or 0) > (t.eval_success or 0))
        mixed_count = sum(1 for t in completed_tasks if (t.eval_success or 0) == (t.eval_failure or 0) and (t.eval_success or 0) > 0)
        no_eval_count = sum(1 for t in completed_tasks if (t.eval_success or 0) == 0 and (t.eval_failure or 0) == 0)

        success_rate = (success_count / total_completed * 100) if total_completed > 0 else 0

        one_week_ago = timezone.now() - timedelta(days=7)
        completed_last_week = Task.objects.filter(status=Task.Status.COMPLETED, updated_at__gte=one_week_ago).count()

        context.update(
            {
                "total_completed": total_completed,
                "success_count": success_count,
                "failure_count": failure_count,
                "mixed_count": mixed_count,
                "no_eval_count": no_eval_count,
                "success_rate": int(success_rate),
                "completed_last_week": completed_last_week,
                "coordinator_ranking": _coordinator_ranking(),
            }
        )
        return context
