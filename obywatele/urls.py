from django.urls import path

from obywatele import views as v

app_name = 'obywatele'

urlpatterns = (
    path('', v.obywatele, name='obywatele'),
    path('audio/token/', v.citizens_audio_token, name='citizens_audio_token'),
    path('audio/preference/', v.citizens_audio_preference, name='citizens_audio_preference'),
    path('audio/leave/', v.citizens_audio_leave_all, name='citizens_audio_leave_all'),
    path('audio/presence/', v.citizens_audio_presence, name='citizens_audio_presence'),
    path('mapa/', v.community_map, name='mapa'),
    path('mapa/data/', v.community_map_data, name='mapa_data'),
    path('onboarding/', v.onboarding_details, name='onboarding_details'),
    path('onboarding/waiting/', v.onboarding_waiting, name='onboarding_waiting'),
    path('resend-email-confirmation/', v.resend_email_confirmation, name='resend_email_confirmation'),
    path('poczekalnia/', v.poczekalnia, name='poczekalnia'),
    path('poczekalnia/<int:pk>/', v.obywatele_szczegoly, name='poczekalnia_szczegoly'),
    path('poczekalnia/<int:pk>/edit/', v.candidate_edit, name='candidate_edit'),
    path('<int:pk>/', v.obywatele_szczegoly, name='obywatele_szczegoly'),
    path('<int:pk>/czaty/', v.citizen_czaty, name='citizen_czaty'),
    path('<int:pk>/zadania/', v.citizen_zadania, name='citizen_zadania'),
    path('<int:pk>/aktywnosc/', v.citizen_aktywnosc, name='citizen_aktywnosc'),
    path('<int:pk>/zalozono/', v.citizen_zalozono, name='citizen_zalozono'),
    path('settings/', v.my_profile, name='my_profile'),
    path('settings/avatar/', v.upload_avatar, name='upload_avatar'),
    path('settings/language/', v.set_user_language, name='set_language'),
    path('toggle_notification/', v.toggle_notification, name='toggle_notification'),
    path('toggle_person_push/<int:pk>/', v.toggle_person_push, name='toggle_person_push'),
    path('<int:pk>/private-note/', v.private_note, name='private_note'),
    path('my_assets/', v.my_assets, name='my_assets'),
    path('my_assets/resources/save/', v.save_resource_assignment, name='save_resource_assignment'),
    path('my_assets/resources/<int:pk>/edit/', v.edit_resource_assignment, name='edit_resource_assignment'),
    path('my_assets/resources/<int:pk>/delete/', v.delete_resource_assignment, name='delete_resource_assignment'),
    path('my_assets/resources/search/', v.search_resource_items, name='search_resource_items'),
    path('nowy/', v.dodaj, name='zaproponuj_osobe'),
    path('change_username/', v.change_username, name='change_username'),
    path('change_email/', v.change_email, name='change_email'),
    path("assets/", v.legacy_resource_catalog, name='assets'),
    path('parameters/', v.parameters, name='parameters'),
    path('settings/delete/', v.request_deletion, name='request_deletion'),
    path('settings/delete/cancel/', v.cancel_deletion, name='cancel_deletion'),
)
