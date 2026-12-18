from django.urls import path, re_path
from django.views.decorators.http import require_safe
from django.views.generic import RedirectView

from .views import (
    AssetCreateView,
    AssetDeleteView,
    AssetDetailView,
    AssetListView,
    AssetUpdateView,
    BookkeepingCategoryAPI,
    BookkeepingCategoryDeleteAPI,
    BookkeepingCategoryEditAPI,
    BookkeepingCategoryItemsAPI,
    BookkeepingCategoryReorderAPI,
    CategoryDetailView,
    CategoryListView,
    PartnerCreateView,
    PartnerDeleteView,
    PartnerDetailView,
    PartnerListView,
    PartnerUpdateView,
    PaymentDueCancelView,
    PaymentDueConfirmView,
    PaymentDueDetailView,
    PaymentPlanCreateView,
    PaymentPlanDeleteView,
    PaymentPlanDetailView,
    PaymentPlanEndView,
    PaymentPlanListView,
    PaymentPlanUpdateView,
    ReportView,
    ResourceListView,
    TransactionClaimView,
    TransactionCreateView,
    TransactionDeleteView,
    TransactionDetailView,
    TransactionListView,
    TransactionUpdateView,
    resource_create,
    resource_entity_delete,
    resource_entity_toggle_closed,
    resource_entity_update,
    resource_search,
)

app_name = 'bookkeeping'

urlpatterns = [
    # Transaction URL (combined incoming/outgoing)
    path('transaction/', TransactionListView.as_view(), name='transaction_list'),
    path('transaction/create/', TransactionCreateView.as_view(), name='transaction_create'),
    path('transaction/<int:pk>/', TransactionDetailView.as_view(), name='transaction_detail'),
    path('transaction/<int:pk>/claim/', TransactionClaimView.as_view(), name='transaction_claim'),
    path('transaction/<int:pk>/update/', TransactionUpdateView.as_view(), name='transaction_update'),
    path('transaction/<int:pk>/delete/', TransactionDeleteView.as_view(), name='transaction_delete'),
    # Asset URLs
    path('asset/', AssetListView.as_view(), name='asset_list'),
    path('asset/create/', AssetCreateView.as_view(), name='asset_create'),
    path('asset/entity/<int:pk>/', AssetDetailView.as_view(), name='asset_entity_detail'),
    path('asset/entity/<int:pk>/update/', AssetUpdateView.as_view(), name='asset_entity_update'),
    path('asset/entity/<int:pk>/delete/', AssetDeleteView.as_view(), name='asset_entity_delete'),
    # Partner URLs
    path('partner/', PartnerListView.as_view(), name='partner_list'),
    path('partner/create/', PartnerCreateView.as_view(), name='partner_create'),
    path('partner/<int:pk>/', PartnerDetailView.as_view(), name='partner_detail'),
    path('partner/<int:pk>/update/', PartnerUpdateView.as_view(), name='partner_update'),
    path('partner/<int:pk>/delete/', PartnerDeleteView.as_view(), name='partner_delete'),
    # Category URLs
    path('category/', CategoryListView.as_view(), name='category_list'),
    path('category/<int:pk>/', CategoryDetailView.as_view(), name='category_detail'),
    # Old bookmarks lead to the manager; the HTML endpoints no longer accept writes.
    re_path(r'^category/(?:create|[0-9]+/(?:update|delete))/$', require_safe(RedirectView.as_view(pattern_name='bookkeeping:category_list'))),
    path('category/api/', BookkeepingCategoryAPI.as_view(), name='category_api'),
    path('category/api/reorder/', BookkeepingCategoryReorderAPI.as_view(), name='category_api_reorder'),
    path('category/api/<int:pk>/edit/', BookkeepingCategoryEditAPI.as_view(), name='category_api_edit'),
    path('category/api/<int:pk>/delete/', BookkeepingCategoryDeleteAPI.as_view(), name='category_api_delete'),
    path('category/api/<int:pk>/items/', BookkeepingCategoryItemsAPI.as_view(), name='category_api_items'),
    # Report URLs
    path('report/', ReportView.as_view(), name='report_list'),
    path('report/<int:year>/', ReportView.as_view(), name='report_by_year'),
    # Expected incoming and outgoing payments.
    path('payment-due/<int:pk>/', PaymentDueDetailView.as_view(), name='payment_due_detail'),
    path('payment-due/<int:pk>/confirm/', PaymentDueConfirmView.as_view(), name='payment_due_confirm'),
    path('payment-due/<int:pk>/cancel/', PaymentDueCancelView.as_view(), name='payment_due_cancel'),
    path('payment-plan/', PaymentPlanListView.as_view(), name='payment_plan_list'),
    path('payment-plan/create/', PaymentPlanCreateView.as_view(), name='payment_plan_create'),
    path('payment-plan/<int:pk>/', PaymentPlanDetailView.as_view(), name='payment_plan_detail'),
    path('payment-plan/<int:pk>/update/', PaymentPlanUpdateView.as_view(), name='payment_plan_update'),
    path('payment-plan/<int:pk>/end/', PaymentPlanEndView.as_view(), name='payment_plan_end'),
    path('payment-plan/<int:pk>/delete/', PaymentPlanDeleteView.as_view(), name='payment_plan_delete'),
    # Member offers and needs, kept separate from financial Asset records.
    path('resource/', ResourceListView.as_view(), name='resource_list'),
    path('resource/create/', resource_create, name='resource_create'),
    path('resource/entity/<int:pk>/update/', resource_entity_update, name='resource_entity_update'),
    path('resource/entity/<int:pk>/delete/', resource_entity_delete, name='resource_entity_delete'),
    path('resource/entity/<int:pk>/close/', resource_entity_toggle_closed, name='resource_entity_toggle_closed'),
    path('resource/search/', resource_search, name='resource_search'),
    # Default view
    path('', TransactionListView.as_view(), name='index'),
]
