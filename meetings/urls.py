from django.urls import path

from . import views

app_name = 'meetings'

urlpatterns = [
    path('api/transcription/', views.transcription_state, name='transcription_state'),
    path('api/transcription/toggle/', views.transcription_toggle, name='transcription_toggle'),
    path('api/transcription/segment/', views.transcription_segment, name='transcription_segment'),
]
