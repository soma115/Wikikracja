import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import connection
from django.db import transaction as db_transaction
from django.db.models import CharField, Q
from django.db.models.functions import Cast
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.generic import DeleteView, DetailView, UpdateView, View

from core.signals import transaction_created, transaction_updated
from core.utils import build_detail_navigation, build_site_url, query_fields
from resources.models import Entity

from ..forms import TransactionForm
from ..models import Category, Transaction
from ..services import category_breakdown, restore_planned_transaction
from .base import BookkeepingListView


def _transaction_list_filters(params):
    category_ids = []
    max_category_pk = connection.ops.integer_field_range(Category._meta.pk.get_internal_type())[1]
    for raw_category_id in params.getlist('category'):
        try:
            category_id = int(raw_category_id) if raw_category_id.isascii() and raw_category_id.isdecimal() else 0
        except ValueError:
            category_id = 0
        if 0 < category_id <= max_category_pk:
            category_ids.append(category_id)

    category_ids = list(Category.objects.filter(pk__in=set(category_ids)).values_list('pk', flat=True))
    transaction_type = params.get('type', '')
    if transaction_type not in dict(Transaction.TYPES):
        transaction_type = ''

    def date_value(key):
        value = (params.get(key) or '').strip()
        if not value:
            return None
        try:
            return parse_date(value)
        except ValueError:
            return None

    sort = params.get('sort', 'date')
    if sort not in ('date', 'none'):
        sort = 'date'
    order = params.get('order', 'desc')
    if order not in ('asc', 'desc'):
        order = 'desc'
    if sort == 'none':
        order = None

    search_query = (params.get('q') or '').strip()
    if len(search_query) < 2:
        search_query = ''

    return {
        'search_query': search_query,
        'category_ids': category_ids,
        'transaction_type': transaction_type,
        'date_from': date_value('date_from'),
        'date_to': date_value('date_to'),
        'date_from_value': (params.get('date_from') or '').strip(),
        'date_to_value': (params.get('date_to') or '').strip(),
        'sort': sort,
        'order': order,
    }


def _transaction_queryset(*, search_query='', category_ids=(), transaction_type='', date_from=None, date_to=None, sort='date', order='desc'):
    queryset = Transaction.objects.select_related('author', 'partner', 'category', 'entity', 'payment_due', 'payment_due__plan', 'payment_due__debtor', 'payment_due__debtor_partner')
    if search_query:
        queryset = queryset.annotate(_search_amount=Cast('amount', output_field=CharField()), _search_payment_date=Cast('payment_received_date', output_field=CharField()))
        search_filter = Q()
        for term in search_query.split():
            term_filter = (
                Q(partner__name__icontains=term)
                | Q(payment_due__name__icontains=term)
                | Q(category__name__icontains=term)
                | Q(entity__code__icontains=term)
                | Q(entity__name__icontains=term)
                | Q(entity__symbol__icontains=term)
                | Q(note__icontains=term)
                | Q(author__username__icontains=term)
                | Q(author__first_name__icontains=term)
                | Q(author__last_name__icontains=term)
                | Q(_search_amount__icontains=term)
                | Q(_search_payment_date__icontains=term)
            )
            amount_query = term.replace(',', '.')
            if amount_query != term:
                term_filter |= Q(_search_amount__icontains=amount_query)
            try:
                amount_value = Decimal(amount_query)
                if amount_value.is_finite():
                    term_filter |= Q(amount=amount_value)
            except InvalidOperation:
                pass

            search_date = None
            try:
                search_date = parse_date(term)
            except ValueError:
                pass
            if search_date is None:
                for date_format in ('%d.%m.%Y', '%d/%m/%Y', '%d-%m-%Y'):
                    try:
                        search_date = datetime.strptime(term, date_format).date()
                        break
                    except ValueError:
                        continue
            if search_date is not None:
                term_filter |= Q(payment_received_date=search_date)

            normalized_term = term.casefold()
            for type_value, type_label in Transaction.TYPES:
                if normalized_term in str(type_label).casefold():
                    term_filter |= Q(type=type_value)
            search_filter |= term_filter
        queryset = queryset.filter(search_filter)
    if category_ids:
        queryset = queryset.filter(category_id__in=category_ids)
    if transaction_type:
        queryset = queryset.filter(type=transaction_type)
    if date_from:
        queryset = queryset.filter(payment_received_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(payment_received_date__lte=date_to)
    if sort == 'none':
        return queryset.order_by('pk')
    prefix = '-' if order == 'desc' else ''
    return queryset.order_by(f'{prefix}payment_received_date', f'{prefix}pk')


def _transaction_queryset_for_filters(filters):
    return _transaction_queryset(
        search_query=filters['search_query'],
        category_ids=filters['category_ids'],
        transaction_type=filters['transaction_type'],
        date_from=filters['date_from'],
        date_to=filters['date_to'],
        sort=filters['sort'],
        order=filters['order'],
    )


def _transaction_sort_items(request, filters):
    sort = filters['sort']
    order = filters['order']
    state = order if sort == 'date' else 'none'
    next_state = 'asc' if state == 'none' else 'desc' if state == 'asc' else 'none'
    params = request.GET.copy()
    params['sort'] = 'date' if next_state != 'none' else 'none'
    if next_state == 'none':
        params.pop('order', None)
    else:
        params['order'] = next_state
    query = params.urlencode()
    return [
        {
            'url': f"{reverse('bookkeeping:transaction_list')}?{query}",
            'label': _('Date'),
            'active': state != 'none',
            'state': state,
            'pre_icon': 'clock',
            'icon': 'up' if state == 'asc' else 'down' if state == 'desc' else None,
        }
    ]


class TransactionListView(BookkeepingListView):
    model = Transaction
    template_name = 'bookkeeping/transaction_list.html'
    context_object_name = 'transactions'
    create_url_name = 'bookkeeping:transaction_create'
    create_label = _('Add transaction')

    def get_queryset(self):
        self.filter_values = _transaction_list_filters(self.request.GET)
        return _transaction_queryset_for_filters(self.filter_values)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        detail_query = self.request.GET.urlencode()
        for item in context['transactions']:
            item.detail_url = reverse('bookkeeping:transaction_detail', kwargs={'pk': item.pk})
            if detail_query:
                item.detail_url = f"{item.detail_url}?{detail_query}"
        context.update(
            {
                'search_query': self.filter_values['search_query'],
                'category_list': list(Category.objects.order_by('order', 'name', 'pk')),
                'current_categories': self.filter_values['category_ids'],
                'category_filter_fields': query_fields(self.request.GET, ('sort', 'order', 'q', 'type', 'date_from', 'date_to')),
                'current_sort': self.filter_values['sort'],
                'current_order': self.filter_values['order'],
                'toolbar_sort_items': _transaction_sort_items(self.request, self.filter_values),
            }
        )
        return context


class TransactionDetailView(LoginRequiredMixin, DetailView):
    model = Transaction

    def get_queryset(self):
        return Transaction.objects.select_related(
            'author', 'partner', 'category', 'entity', 'payment_due', 'payment_due__treasurer', 'payment_due__plan', 'payment_due__plan__treasurer', 'payment_due__debtor', 'payment_due__debtor_partner'
        )

    template_name = 'bookkeeping/transaction_detail.html'
    context_object_name = 'transaction'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filters = _transaction_list_filters(self.request.GET)
        context.update(build_detail_navigation(self.request, _transaction_queryset_for_filters(filters), self.object.pk, 'bookkeeping:transaction_detail'))
        return context


def _asset_decimal_places_json():
    entities = Entity.objects.filter(entity_type=Entity.Type.FINANCIAL_ASSET)
    return json.dumps({str(entity.pk): entity.decimal_places for entity in entities})


class TransactionCreateView(LoginRequiredMixin, View):
    template_name = 'bookkeeping/transaction_form.html'

    def get(self, request):
        transaction_form = TransactionForm()
        return render(request, self.template_name, {'transaction_form': transaction_form, 'asset_decimal_places_json': _asset_decimal_places_json()})

    def post(self, request):
        transaction_form = TransactionForm(request.POST)

        if transaction_form.is_valid():
            transaction_data = transaction_form.cleaned_data

            transaction = Transaction(
                type=transaction_data['type'],
                entity=transaction_data['entity'],
                partner=transaction_data['partner'],
                category=transaction_data['category'],
                amount=transaction_data['amount'],
                payment_received_date=transaction_data['payment_received_date'],
                note=transaction_data['note'],
                author=request.user,
            )
            transaction.created_date = timezone.now()
            transaction.save()
            transaction_url = build_site_url(reverse('bookkeeping:transaction_detail', kwargs={'pk': transaction.pk}))
            db_transaction.on_commit(lambda: transaction_created.send(sender=Transaction, transaction=transaction, url=transaction_url))

            return redirect('bookkeeping:transaction_detail', pk=transaction.pk)

        return render(request, self.template_name, {'transaction_form': transaction_form, 'asset_decimal_places_json': _asset_decimal_places_json()})


class TransactionClaimView(LoginRequiredMixin, View):
    def post(self, request, pk):
        if not request.user.is_active:
            return HttpResponseForbidden()
        with db_transaction.atomic():
            transaction = get_object_or_404(Transaction.objects.select_for_update(), pk=pk)
            if transaction.author_id is not None or transaction.status == Transaction.Status.PLANNED:
                return redirect('bookkeeping:transaction_detail', pk=pk)
            transaction.author = request.user
            transaction.save(update_fields=['author'])
        return redirect('bookkeeping:transaction_detail', pk=pk)


class TransactionUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Transaction
    form_class = TransactionForm
    template_name = 'bookkeeping/transaction_form.html'

    def test_func(self):
        transaction = self.get_object()
        return self.request.user == transaction.author and transaction.status == Transaction.Status.POSTED

    def get_success_url(self):
        next_url = self.request.GET.get('next')
        if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={self.request.get_host()}, require_https=self.request.is_secure()):
            return next_url
        return reverse_lazy('bookkeeping:transaction_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, _('Saved.'))
        transaction = self.object
        transaction_url = build_site_url(reverse('bookkeeping:transaction_detail', kwargs={'pk': transaction.pk}))
        db_transaction.on_commit(lambda: transaction_updated.send(sender=Transaction, transaction=transaction, url=transaction_url))
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'form' in context:
            context['transaction_form'] = context['form']
        context['asset_decimal_places_json'] = _asset_decimal_places_json()
        return context


class TransactionDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Transaction
    template_name = 'bookkeeping/transaction_confirm_delete.html'
    success_url = reverse_lazy('bookkeeping:transaction_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cancel_url'] = reverse_lazy('bookkeeping:transaction_detail', kwargs={'pk': self.object.pk})
        return context

    def test_func(self):
        transaction = self.get_object()
        return self.request.user == transaction.author and transaction.status == Transaction.Status.POSTED

    def form_valid(self, form):
        payment_due_id = self.object.payment_due_id
        response = super().form_valid(form)
        if payment_due_id:
            restore_planned_transaction(payment_due_id)
        return response


class ReportView(LoginRequiredMixin, View):
    template_name = 'bookkeeping/report_list.html'

    def get(self, request, year=None):
        try:
            year = int(request.GET.get('year', year)) if year or request.GET.get('year') else timezone.now().year
        except (ValueError, TypeError):
            year = timezone.now().year

        year_pivot, year_assets, year_totals = category_breakdown(year=year)
        all_pivot, all_assets, all_totals = category_breakdown()

        available_years = (
            Transaction.objects.filter(status=Transaction.Status.POSTED)
            .dates('payment_received_date', 'year')
            .values_list('payment_received_date__year', flat=True)
            .distinct()
            .order_by('-payment_received_date__year')
        )

        context = {
            'year_pivot': year_pivot,
            'year_assets': year_assets,
            'year_totals': year_totals,
            'year_uses_fallback': len(year_assets) > self.MAX_ASSETS_FOR_PIVOT,
            'all_pivot': all_pivot,
            'all_assets': all_assets,
            'all_totals': all_totals,
            'all_uses_fallback': len(all_assets) > self.MAX_ASSETS_FOR_PIVOT,
            'year': year,
            'available_years': available_years,
        }

        return render(request, self.template_name, context)

    # Próg powyżej którego pivot kategorie × aktywa staje się nieczytelny (za szeroki).
    # Wtedy template przełącza się na fallback "sekcje per waluta" (Wzorzec 1).
    MAX_ASSETS_FOR_PIVOT = 5
