from django.urls import path

from . import views

app_name = 'board'

urlpatterns = [
    path('', views.board, name='start'),
    path('public/', views.public_board, name='public_start'),
    path('public/view/<int:pk>/', views.public_view_post, name='public_view_post'),
    path('public/<slug:slug>/', views.public_view_post_by_slug, name='public_view_post_by_slug'),
    path('create/', views.PostCreateView.as_view(), name='create_post'),
    path('edit/<int:pk>/', views.PostUpdateView.as_view(), name='edit_post'),
    path('view/<int:pk>/', views.view_post, name='view_post'),
    path('view/<slug:slug>/', views.view_post_by_slug, name='view_post_by_slug'),
    path('version/<int:version_id>/featured-image/', views.serve_version_featured_image, name='serve_version_featured_image'),
    path('version/attachment/<int:attachment_id>/', views.serve_version_attachment, name='serve_version_attachment'),
    path('delete/<int:pk>/', views.delete_post, name='delete_post'),
    path('restore/<int:pk>/', views.restore_post, name='restore_post'),
    path('edit/<int:pk>/featured-image/delete/', views.delete_featured_image, name='delete_featured_image'),
    path('edit/<int:pk>/attachment/<int:attachment_id>/delete/', views.delete_attachment, name='delete_attachment'),
    path('api/categories/', views.PostCategoryAPI.as_view(), name='api_categories'),
    path('api/categories/<int:pk>/edit/', views.PostCategoryEditAPI.as_view(), name='api_category_edit'),
    path('api/categories/<int:pk>/delete/', views.PostCategoryDeleteAPI.as_view(), name='api_category_delete'),
    path('api/categories/<int:pk>/items/', views.PostCategoryItemsAPI.as_view(), name='api_category_items'),
    path('api/categories/reorder/', views.PostCategoryReorderAPI.as_view(), name='api_category_reorder'),
]
