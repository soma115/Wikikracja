from typing import List

from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.urls import URLPattern, URLResolver, include, path, re_path
from django.views.generic import RedirectView
from django.views.static import serve

from board import views as bv
from chat import views as cv
from home import views as hv
from obywatele import views as ov

urlpatterns: List[URLPattern | URLResolver] = [
    path('', include('home.urls')),
    path('logout/', auth_views.LogoutView.as_view(next_page='/login/'), name='logout'),
    path('login/', RedirectView.as_view(url='/accounts/login/'), name='login'),
    path('haslo/', hv.haslo, name='haslo'),
    path('change_email/', ov.change_email, name='change_email'),
    path('kandydaci/', RedirectView.as_view(url='/obywatele/poczekalnia/'), name='kandydaci'),
    path('accounts/', include('allauth.urls')),
    path('favicon.ico', RedirectView.as_view(url='/static/home/images/favicon.ico')),
    path('captcha/', include('captcha.urls')),
    path('contact', cv.guest_message, name='contact'),
    path('email/unsubscribe/<str:token>/', ov.unsubscribe_notifications, name='unsubscribe_notifications'),
    path('glosowania/', include('glosowania.urls', namespace='glosowania')),
    path('obywatele/', include('obywatele.urls', namespace='obywatele')),
    path('meetings/', include('meetings.urls', namespace='meetings')),
    # Transitional transcription URLs kept for already-open browser tabs.
    path('chat/api/transcription/', include('meetings.legacy_urls')),
    path('chat/', include('chat.urls', namespace='chat')),
    path('bookkeeping/', include('bookkeeping.urls', namespace='bookkeeping')),
    path('board/', include('board.urls', namespace='board')),
    path('events/', include('events.urls', namespace='events')),
    path('tasks/', include('tasks.urls', namespace='tasks')),
    path('ankiety/', include('ankiety.urls', namespace='ankiety')),
    path('i18n/', include('django.conf.urls.i18n')),
    path('docs/UI_STANDARDS.html', serve, {'document_root': settings.BASE_DIR / 'docs', 'path': 'UI_STANDARDS.html'}, name='ui_standards'),
    path('docs/ui-standards.css', serve, {'document_root': settings.BASE_DIR / 'docs', 'path': 'ui-standards.css'}, name='ui_standards_css'),
    path('<slug:slug>/', bv.view_post_by_slug, name='board_post_by_slug'),
]

# Serve static files only in DEBUG mode (WhiteNoise handles this in production)
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    if settings.DEBUG_TOOLBAR:
        from debug_toolbar.toolbar import debug_toolbar_urls

        urlpatterns += debug_toolbar_urls()
    urlpatterns += [path("__reload__/", include("django_browser_reload.urls"))]

# Media files (user uploads) - must be served in all environments
# In production, Django will serve these (inefficient but works)
# TODO: Consider adding nginx sidecar for better performance

urlpatterns += [
    re_path(r'^media/board/featured/(?P<path>.*)$', bv.serve_featured_image, name='board_featured_image'),
    re_path(r'^media/board/attachments/(?P<path>.*)$', bv.serve_post_attachment, name='board_post_attachment'),
    re_path(r'^media/uploads/(?P<path>.*)$', bv.serve_uploaded_media, name='uploaded_media'),
    re_path(r'^media/avatars/(?P<path>.*)$', bv.serve_avatar_media, name='avatar_media'),
    re_path(r'^media/site_branding/(?P<path>.*)$', bv.serve_site_branding_media, name='site_branding_media'),
]
'''
allauth:
Note that you do not necessarily need the URLs provided by django.contrib.auth.urls.
Instead of the URLs login, logout, and password_change (among others),
you can use the URLs provided by allauth: account_login, account_logout, account_set_password…
'''
