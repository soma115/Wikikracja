from urllib.parse import quote_plus

from django.db.models import Q
from django.db.models.functions import Coalesce
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _

from ..forms import PartnerForm
from ..models import Partner, PaymentDue, PaymentPlan
from .base import BookkeepingCreateView, BookkeepingDetailView, BookkeepingListView, BookkeepingUpdateView, ProtectedDeleteView


class PartnerListView(BookkeepingListView):
    model = Partner
    template_name = 'bookkeeping/partner_list.html'
    context_object_name = 'partners'
    create_url_name = 'bookkeeping:partner_create'
    create_label = _('Add partner')

    def get_queryset(self):
        sort = self.request.GET.get('sort', 'name')
        order = self.request.GET.get('order', 'asc')
        search_query = self.request.GET.get('q', '').strip()
        allowed = ['name', 'city', 'country', 'web_page', 'notes']
        if sort not in [*allowed, 'none']:
            sort = 'name'
        if sort == 'none':
            order = None
        elif order not in ('asc', 'desc'):
            order = 'asc'
        descending = order == 'desc'
        queryset = Partner.objects.all()
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query)
                | Q(locality__name__icontains=search_query)
                | Q(city_legacy__icontains=search_query)
                | Q(country__name__icontains=search_query)
                | Q(country_legacy__icontains=search_query)
                | Q(street__icontains=search_query)
                | Q(house_number__icontains=search_query)
                | Q(web_page__icontains=search_query)
                | Q(notes__icontains=search_query)
            )
        if sort == 'none':
            return queryset
        expressions = {'city': Coalesce('locality__name', 'city_legacy'), 'country': Coalesce('country__name', 'country_legacy')}
        expression = expressions.get(sort)
        if expression is not None:
            return queryset.order_by(expression.desc() if descending else expression.asc())
        return queryset.order_by(('-' if descending else '') + sort)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        current_sort = self.request.GET.get('sort', 'name')
        current_order = self.request.GET.get('order', 'asc')
        fields = (('name', _('Name'), 'list'), ('city', _('City'), 'map-marker-alt'), ('web_page', _('Web Page'), 'globe'), ('notes', _('Notes'), 'file-lines'))
        if current_sort not in [field for field, _, _ in fields] + ['none']:
            current_sort = 'name'
        if current_sort == 'none':
            current_order = None
        elif current_order not in ('asc', 'desc'):
            current_order = 'asc'
        search_query = self.request.GET.get('q', '').strip()
        query_suffix = f'&q={quote_plus(search_query)}' if search_query else ''
        context['current_sort'] = current_sort
        context['current_order'] = current_order

        def state(field):
            return current_order if current_sort == field else 'none'

        def next_state(field):
            current = state(field)
            return 'asc' if current == 'none' else 'desc' if current == 'asc' else 'none'

        context['toolbar_sort_items'] = [
            {
                'url': f'?sort={field}&order={next_state(field)}{query_suffix}' if next_state(field) != 'none' else f'?sort=none{query_suffix}',
                'label': label,
                'active': current_sort == field,
                'state': state(field),
                'pre_icon': icon,
                'icon': 'up' if state(field) == 'asc' else 'down' if state(field) == 'desc' else None,
            }
            for field, label, icon in fields
        ]
        return context


class PartnerDetailView(BookkeepingDetailView):
    model = Partner
    template_name = 'bookkeeping/partner_detail.html'
    context_object_name = 'partner'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        current_ordering = Partner.objects.order_by('pk')
        ids = list(current_ordering.values_list('pk', flat=True))
        current_index = ids.index(self.object.pk)
        context['prev_partner'] = current_ordering[current_index - 1] if current_index > 0 else None
        context['next_partner'] = current_ordering[current_index + 1] if current_index < len(ids) - 1 else None
        return context


class PartnerCreateView(BookkeepingCreateView):
    model = Partner
    form_class = PartnerForm
    success_url_name = 'bookkeeping:partner_list'


class PartnerUpdateView(BookkeepingUpdateView):
    model = Partner
    form_class = PartnerForm
    success_url_name = 'bookkeeping:partner_list'


class PartnerDeleteView(ProtectedDeleteView):
    model = Partner
    success_url = reverse_lazy('bookkeeping:partner_list')
    protect_field = 'partner'
    protect_message = _('Cannot delete partner while it is referenced by transactions, payment plans, or payment dues. Reassign or remove those references first.')

    def _payment_plan_dependencies(self):
        return PaymentPlan.objects.filter(Q(partner=self.object) | Q(debtor_partners=self.object)).distinct()

    def _payment_due_dependencies(self):
        return PaymentDue.objects.filter(Q(partner=self.object) | Q(debtor_partner=self.object)).distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['related_payment_plans'] = list(self._payment_plan_dependencies())
        context['related_payment_dues'] = list(self._payment_due_dependencies().select_related('plan'))
        if context['related_payment_plans'] or context['related_payment_dues']:
            context['has_dependencies'] = True
            context['error'] = context.get('error') or str(self.protect_message)
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self._payment_plan_dependencies().exists() or self._payment_due_dependencies().exists():
            request.session['delete_error'] = str(self.protect_message)
            return redirect(request.path)
        return super().post(request, *args, **kwargs)
