"""Transitional un-namespaced routes kept for already-open browser tabs."""

from django.urls import path

from . import views

urlpatterns = [path('', views.transcription_state), path('toggle/', views.transcription_toggle), path('segment/', views.transcription_segment)]
