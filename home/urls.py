from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path('healthz/live/', views.healthz_live, name='healthz_live'),
    path('healthz/ready/', views.healthz_ready, name='healthz_ready'),
    path('', views.home, name='home'),
    path('mark-as-read/', views.mark_as_read, name='mark_as_read'),
    path('mark-all-read/', views.mark_all_read, name='mark_all_read'),
    path('mark-unread/', views.mark_unread, name='mark_unread'),
    path('toggle-bookmark/', views.toggle_bookmark, name='toggle_bookmark'),
    path('save-filter-state/', views.save_filter_state, name='save_filter_state'),
    path('dashboard-tiles/', views.dashboard_tiles, name='dashboard_tiles'),
    path('aktywnosc/', views.activity_page, name='activity'),
    path('ustawienia-grupy/', views.group_settings, name='group_settings'),
    path('site-settings/', RedirectView.as_view(pattern_name='group_settings', permanent=True), name='legacy_site_settings'),
    path('search/', views.global_search, name='search'),
    path('link-titles/', views.link_titles, name='link_titles'),
    # reset password
    # https://simpleisbetterthancomplex.com/tutorial/2016/09/19/how-to-create-password-reset-view.html
    path('password_reset/', auth_views.PasswordResetView.as_view(template_name='home/password_reset_form.html'), name='password_reset'),
    path('password_reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='home/password_reset_done.html'), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='home/password_reset_confirm.html'), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(template_name='home/password_reset_complete.html'), name='password_reset_complete'),
    # for generating dynamic manifest content
    path('manifest.json', views.manifest, name='manifest'),
    # Service Worker - serve with correct MIME type
    path('firebase-messaging-sw.js', views.firebase_messaging_sw, name='firebase-messaging-sw'),
    path('dynamic-settings.js', views.dynamic_settings_js, name='dynamic-settings'),
]
