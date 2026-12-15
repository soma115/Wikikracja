from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext_lazy as _

from resources.models import Entity

from ..forms import AssetForm
from .base import BookkeepingCreateView, BookkeepingDetailView, BookkeepingListView, BookkeepingUpdateView, ProtectedDeleteView


class AssetListView(BookkeepingListView):
    model = Entity
    template_name = 'bookkeeping/asset_list.html'
    create_url_name = 'bookkeeping:asset_create'
    create_label = _('Add asset')

    def get_queryset(self):
        search_query = self.request.GET.get('q', '').strip()
        queryset = Entity.objects.filter(entity_type=Entity.Type.FINANCIAL_ASSET)
        if search_query:
            queryset = queryset.filter(Q(code__icontains=search_query) | Q(name__icontains=search_query) | Q(symbol__icontains=search_query))
        return queryset.order_by('code', 'pk')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for entity in context['object_list']:
            _set_financial_asset_urls(entity)
        return context


def _set_financial_asset_urls(entity):
    route_names = ('bookkeeping:asset_entity_detail', 'bookkeeping:asset_entity_update', 'bookkeeping:asset_entity_delete')
    entity.detail_url, entity.update_url, entity.delete_url = (reverse(route_name, kwargs={'pk': entity.pk}) for route_name in route_names)


def _financial_entity_for_entity_pk(entity_pk):
    return get_object_or_404(Entity, pk=entity_pk, entity_type=Entity.Type.FINANCIAL_ASSET)


class AssetDetailView(BookkeepingDetailView):
    model = Entity
    template_name = 'bookkeeping/asset_detail.html'
    context_object_name = 'asset'

    def get_object(self, queryset=None):
        return _financial_entity_for_entity_pk(self.kwargs['pk'])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        _set_financial_asset_urls(context['asset'])
        return context


class AssetCreateView(BookkeepingCreateView):
    model = Entity
    form_class = AssetForm
    template_name = 'bookkeeping/asset_form.html'
    success_url_name = 'bookkeeping:asset_list'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['instance'] = Entity(entity_type=Entity.Type.FINANCIAL_ASSET)
        return kwargs


class AssetUpdateView(BookkeepingUpdateView):
    model = Entity
    form_class = AssetForm
    template_name = 'bookkeeping/asset_form.html'
    success_url_name = 'bookkeeping:asset_list'

    def get_object(self, queryset=None):
        return _financial_entity_for_entity_pk(self.kwargs['pk'])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        _set_financial_asset_urls(context['object'])
        return context


class AssetDeleteView(ProtectedDeleteView):
    model = Entity
    template_name = 'bookkeeping/asset_confirm_delete.html'
    success_url = reverse_lazy('bookkeeping:asset_list')
    protect_field = 'entity'
    protect_message = _("Cannot delete asset because it is in use. Remove all transactions that use it first.")

    def get_queryset(self):
        return Entity.objects.filter(entity_type=Entity.Type.FINANCIAL_ASSET)

    def get_object(self, queryset=None):
        return _financial_entity_for_entity_pk(self.kwargs['pk'])
