from django.db.models import Q
from django.db.models.functions import Coalesce
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _

from core.utils import build_detail_navigation, normalize_sort_order, query_fields, toolbar_sort_items

from ..forms import PartnerForm
from ..models import Partner, PaymentDue, PaymentPlan
from .base import BookkeepingCreateView, BookkeepingDetailView, BookkeepingListView, BookkeepingUpdateView, ProtectedDeleteView

PARTNER_SORT_FIELDS = (('name', _('Name'), 'list'), ('city', _('City'), 'map-marker-alt'), ('web_page', _('Web Page'), 'globe'), ('notes', _('Notes'), 'file-lines'))


def _partner_list_queryset(params):
    """Return the filtered and ordered partner queryset shared by the list and detail navigation."""
    allowed = [field for field, _, _ in PARTNER_SORT_FIELDS] + ['country', 'none']
    sort, order = normalize_sort_order(params, allowed, default_sort='name', default_order='asc')
    search_query = params.get('q', '').strip()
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
        return queryset.order_by('pk'), sort, order
    expressions = {'city': Coalesce('locality__name', 'city_legacy'), 'country': Coalesce('country__name', 'country_legacy')}
    expression = expressions.get(sort)
    if expression is not None:
        return queryset.order_by(expression.desc() if descending else expression.asc(), 'pk'), sort, order
    return queryset.order_by(('-' if descending else '') + sort, 'pk'), sort, order


class PartnerListView(BookkeepingListView):
    model = Partner
    template_name = 'bookkeeping/partner_list.html'
    context_object_name = 'partners'
    create_url_name = 'bookkeeping:partner_create'
    create_label = _('Add partner')
    sort_fields = PARTNER_SORT_FIELDS

    def get_queryset(self):
        queryset, self.sort, self.order = _partner_list_queryset(self.request.GET)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET
        context['search_filter_fields'] = query_fields(params, ('sort', 'order'))
        context['toolbar_sort_items'] = toolbar_sort_items(self.request.path, params, self.sort, self.order, self.sort_fields)
        return context


class PartnerDetailView(BookkeepingDetailView):
    model = Partner
    template_name = 'bookkeeping/partner_detail.html'
    context_object_name = 'partner'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        navigation_items, __, __ = _partner_list_queryset(self.request.GET)
        context.update(build_detail_navigation(self.request, navigation_items, self.object.pk, 'bookkeeping:partner_detail'))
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
