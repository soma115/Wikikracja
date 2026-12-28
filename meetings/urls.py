from django.urls import path

from . import views

app_name = 'meetings'

urlpatterns = [
    path('', views.index, name='index'),
    path('api/transcription/', views.transcription_state, name='transcription_state'),
    path('api/transcription/toggle/', views.transcription_toggle, name='transcription_toggle'),
    path('api/transcription/segment/', views.transcription_segment, name='transcription_segment'),
    path('api/topic/', views.topic_state, name='topic_state'),
    path('api/topic/set/', views.topic_set, name='topic_set'),
    path('api/topic/clear/', views.topic_clear, name='topic_clear'),
    path('api/presence/', views.presence, name='presence'),
]
