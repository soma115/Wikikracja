from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from ..models import Category

User = get_user_model()


def _safe_next_url(request):
    next_url = request.POST.get("next")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return next_url
    return None


def _task_action_denied(request, task, error="action not allowed"):
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": False, "error": error}, status=403)
    return redirect(_safe_next_url(request) or "tasks:detail", pk=task.pk)


def _task_sort_context(request):
    sort = request.GET.get('sort', 'date')
    if sort not in ('date', 'score', 'buzz', 'none'):
        sort = 'date'
    order = request.GET.get('order', 'desc') if sort != 'none' else None
    if order not in ('asc', 'desc', None):
        order = 'desc'
    tab = request.GET.get('tab', 'mine')
    if tab not in ('mine', 'awaiting', 'active', 'finished'):
        tab = 'mine'
    valid_slugs = set(Category.objects.values_list('slug', flat=True))
    categories = [c for c in request.GET.getlist('category') if c in valid_slugs]
    return sort, order, tab, categories
