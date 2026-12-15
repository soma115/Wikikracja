from django.http import JsonResponse
from django.utils.text import slugify

from categories.views import CategoryAPIBase, CategoryDeleteAPI, CategoryEditAPI, CategoryReorderAPI

from ..models import Category


class TaskCategorySlugMixin:
    def serialize(self, cat):
        data = super().serialize(cat)
        data["slug"] = cat.slug
        return data


class TaskCategoryAPI(TaskCategorySlugMixin, CategoryAPIBase):
    model = Category
    related_count_field = "tasks"
    order_field = "order"

    def post(self, request):
        # Unikalny slug generuje Category.save() — tutaj tylko walidacja nazwy.
        name = request.POST.get("name", "").strip()
        if name and not slugify(name):
            return JsonResponse({"error": "Invalid name."}, status=400)
        return super().post(request)


class TaskCategoryEditAPI(TaskCategorySlugMixin, CategoryEditAPI):
    model = Category


class TaskCategoryDeleteAPI(CategoryDeleteAPI):
    model = Category
    related_count_field = "tasks"
    block_if_in_use = False


class TaskCategoryReorderAPI(CategoryReorderAPI):
    model = Category
    order_field = "order"
