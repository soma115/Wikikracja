from django.urls import path

from . import push_api, views

app_name = 'chat'

urlpatterns = [
    path('', views.chat, name='chat'),
    path('dm/<int:pk>/', views.open_dm, name='open_dm'),
    path('add_room/', views.add_room, name='add_room'),
    path('api/rooms/search/', views.search_rooms, name='search_rooms'),
    path('api/room/<int:room_id>/mention/', views.mention_suggestion, name='mention_suggestion'),
    path('upload/', views.upload_image),
    # Push notification API endpoints
    path('api/push/register/', push_api.PushDeviceRegisterView.as_view(), name='push_register'),
    path('api/push/unregister/', push_api.PushDeviceUnregisterView.as_view(), name='push_unregister'),
    path('api/push/ack/', push_api.PushNotificationAckView.as_view(), name='push_ack'),
    # Meeting transcription (global toggle + audio segments)
    path('api/transcription/', views.transcription_state, name='transcription_state'),
    path('api/transcription/toggle/', views.transcription_toggle, name='transcription_toggle'),
    path('api/transcription/segment/', views.transcription_segment, name='transcription_segment'),
    # Unread count API (used by home page badge refresh)
    path('api/unread-count/', views.unread_count, name='unread_count'),
    # Rename room
    path('api/room/<int:room_id>/rename/', views.rename_room, name='rename_room'),
    # Anonymous guest message submission
    path('guest-message/', views.guest_message, name='guest_message'),
    path('federation/info/', views.federation_info, name='federation_info'),
    path('federation/message/', views.federation_message, name='federation_message'),
]
