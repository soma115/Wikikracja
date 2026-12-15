from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from core.utils import default_toolbar_views

from ..models import Transaction


class ProtectedDeleteView(LoginRequiredMixin, DeleteView):
    """DeleteView that refuses to delete an object still referenced by transactions.

    Subclasses set `protect_field` (the Transaction FK name pointing at `model`)
    and `protect_message` (shown to the user when deletion is blocked).
    """

    protect_field = None
    protect_message = None

    def _related_transactions(self):
        return Transaction.objects.filter(**{self.protect_field: self.object})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        related_transactions = self._related_transactions()
        context['related_transactions'] = related_transactions
        context['has_dependencies'] = related_transactions.exists()
        context['cancel_url'] = self.get_success_url()

        if 'delete_error' in self.request.session:
            context['error'] = self.request.session.pop('delete_error')

        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()

        if self._related_transactions().exists():
            # str(): protect_message to gettext_lazy proxy, który nie serializuje się do sesji.
            request.session['delete_error'] = str(self.protect_message)
            return redirect(request.path)

        try:
            return super().delete(request, *args, **kwargs)
        except Exception as e:
            request.session['delete_error'] = str(e)
            return redirect(request.path)


def _bookkeeping_toolbar(create_url=None, create_label=None):
    """Build CTA context for the shared toolbar in bookkeeping list views."""
    ctx = {'cta_end': True}
    if create_url:
        ctx['cta_url'] = create_url
        ctx['cta_label'] = create_label or _('Add')
        ctx['cta_icon'] = 'plus'
    return ctx


class BookkeepingListView(LoginRequiredMixin, ListView):
    """ListView injecting the shared add-button toolbar."""

    create_url_name = None
    create_label = None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        create_url = reverse_lazy(self.create_url_name) if self.create_url_name else None
        context.update(_bookkeeping_toolbar(create_url=create_url, create_label=self.create_label))
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['detail_query'] = self.request.GET.urlencode()
        context['toolbar_views'] = default_toolbar_views()
        return context


class BookkeepingDetailView(LoginRequiredMixin, DetailView):
    """Shared authenticated detail view for bookkeeping models."""


class BookkeepingCreateView(LoginRequiredMixin, CreateView):
    """Shared authenticated create view with a declarative list redirect."""

    success_url_name = None

    def get_success_url(self):
        return reverse(self.success_url_name)


class BookkeepingUpdateView(LoginRequiredMixin, UpdateView):
    """Shared authenticated update view with a declarative list redirect."""

    success_url_name = None

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, _('Saved.'))
        return response

    def get_success_url(self):
        return reverse(self.success_url_name)
