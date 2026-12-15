from django.db import IntegrityError
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _

from categories.views import CategoryAPIBase, CategoryDeleteAPI, CategoryEditAPI, CategoryItemsAPI, CategoryReorderAPI

from ..models import Category
from .base import BookkeepingCreateView, BookkeepingDetailView, BookkeepingListView, BookkeepingUpdateView, ProtectedDeleteView


def _category_name_error(name, *, exclude_pk=None):
    if not name:
        return _('Category name is required.')
    if len(name) > Category._meta.get_field('name').max_length:
        return _('Category name is too long.')
    duplicates = Category.objects.filter(name=name)
    if exclude_pk is not None:
        duplicates = duplicates.exclude(pk=exclude_pk)
    if duplicates.exists():
        return _('A category with this name already exists.')
    return None


class BookkeepingCategoryAPI(CategoryAPIBase):
    model = Category
    related_count_field = 'transaction'
    order_field = 'order'

    def _get_queryset(self):
        return super()._get_queryset().annotate(payment_plan_count=Count('payment_plans', distinct=True), payment_due_count=Count('payment_dues', distinct=True))

    def serialize(self, category):
        data = super().serialize(category)
        data['item_count'] += getattr(category, 'payment_plan_count', 0) + getattr(category, 'payment_due_count', 0)
        return data

    def post(self, request):
        name = (request.POST.get('name') or '').strip()
        error = _category_name_error(name)
        if error:
            return JsonResponse({'error': str(error)}, status=400)
        try:
            return super().post(request)
        except IntegrityError:
            return JsonResponse({'error': str(_('A category with this name already exists.'))}, status=409)


class BookkeepingCategoryEditAPI(CategoryEditAPI):
    model = Category

    def post(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        if category.is_protected:
            return JsonResponse({'error': str(_('This category is protected and cannot be edited.'))}, status=403)
        name = (request.POST.get('name') or '').strip()
        error = _category_name_error(name, exclude_pk=category.pk)
        if error:
            return JsonResponse({'error': str(error)}, status=400)
        try:
            return super().post(request, pk)
        except IntegrityError:
            return JsonResponse({'error': str(_('A category with this name already exists.'))}, status=409)


class BookkeepingCategoryDeleteAPI(CategoryDeleteAPI):
    model = Category

    def post(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        if category.is_protected:
            return JsonResponse({'error': str(_('This category is protected and cannot be deleted.'))}, status=403)
        if category.transaction_set.exists() or category.payment_plans.exists() or category.payment_dues.exists():
            return JsonResponse({'error': str(CategoryDeleteView.protect_message)}, status=409)
        category.delete()
        self.after_write()
        return JsonResponse({'ok': True})


class BookkeepingCategoryItemsAPI(CategoryItemsAPI):
    model = Category
    related_field = 'transaction_set'
    item_label_field = 'partner__name'

    def get(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        transactions = category.transaction_set.order_by('partner__name', 'pk')
        plans = category.payment_plans.order_by('name', 'pk')
        dues = category.payment_dues.order_by('due_date', 'name', 'pk')
        total = transactions.count() + plans.count() + dues.count()
        items = [f'{_("Transaction")}: {name or _("Unknown")}' for name in transactions.values_list('partner__name', flat=True)[: self.limit]]
        if len(items) < self.limit:
            items.extend(f'{_("Payment plan")}: {name}' for name in plans.values_list('name', flat=True)[: self.limit - len(items)])
        if len(items) < self.limit:
            items.extend(f'{_("Payment due")}: {name}' for name in dues.values_list('name', flat=True)[: self.limit - len(items)])
        return JsonResponse({'items': items, 'count': total})


class BookkeepingCategoryReorderAPI(CategoryReorderAPI):
    model = Category
    order_field = 'order'


class CategoryListView(BookkeepingListView):
    model = Category
    template_name = 'bookkeeping/category_list.html'
    create_url_name = None
    create_label = _('Add category')

    def get_queryset(self):
        search_query = self.request.GET.get('q', '').strip()
        queryset = Category.objects.all()
        if search_query:
            queryset = queryset.filter(name__icontains=search_query)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(cta_url='', cta_button='manageCategoriesButton', cta_modal_id='manageCategoriesModal', cta_icon='gear', cta_label=_('Manage categories'))
        return context


class CategoryDetailView(BookkeepingDetailView):
    model = Category
    template_name = 'bookkeeping/category_detail.html'
    context_object_name = 'category'


class CategoryCreateView(BookkeepingCreateView):
    model = Category
    fields = ['name', 'description']
    success_url_name = 'bookkeeping:category_list'


class CategoryUpdateView(BookkeepingUpdateView):
    model = Category
    fields = ['name', 'description']
    success_url_name = 'bookkeeping:category_list'

    def get_object(self, queryset=None):
        category = super().get_object(queryset)
        if category.is_protected:
            raise Http404
        return category


class CategoryDeleteView(ProtectedDeleteView):
    model = Category
    success_url = reverse_lazy('bookkeeping:category_list')
    protect_field = 'category'
    protect_message = _("Cannot delete category because it is used by transactions or payment plans. Reassign or remove those items first.")

    def get_object(self, queryset=None):
        category = super().get_object(queryset)
        if category.is_protected:
            raise Http404
        return category

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self.object.payment_plans.exists() or self.object.payment_dues.exists():
            request.session['delete_error'] = str(self.protect_message)
            return redirect(request.path)
        return super().post(request, *args, **kwargs)
