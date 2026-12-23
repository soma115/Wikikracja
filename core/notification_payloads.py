"""Notification payload construction shared by push and websocket transports."""

import logging
import os
import uuid
from urllib.parse import urlsplit, urlunsplit

from django.conf import settings
from firebase_admin import messaging

from core.utils import build_site_url
from site_settings.models import SiteParameters
from site_settings.services import get_branding_version

log = logging.getLogger(__name__)

# Prefix for every log line in the notification build/send/receive pipeline so the
# whole journey of a notification can be found with a single search — in server logs
# and in the browser console (see chat/static/chat/js/*.js, which use the same tag) —
# regardless of which of the many code paths (FCM, WebSocket, chat, events, votes,
# citizens...) it went through.
NOTIF_LOG_TAG = "[NOTIFDBG]"


def _icon_url():
    ss = SiteParameters.get()
    derived_favicon = os.path.join(settings.MEDIA_ROOT, 'site_branding', 'derived', 'light', 'favicon.ico')
    if (ss.brand_mark_light or ss.brand_mark_dark) and os.path.isfile(derived_favicon):
        version = get_branding_version(ss)
        # Theme-unaware context: the light-theme variant is the canonical icon.
        return build_site_url(f'/media/site_branding/derived/light/favicon.ico?v={version}')
    return build_site_url('/static/home/images/favicon.ico')


def build_notification(title, body, click_action, tag, icon=None, **extra):
    """Build a notification payload shared by FCM and WebSocket dispatchers.

    Every notification gets a unique `notification_id` so its journey (built ->
    sent via FCM/WebSocket -> shown/clicked/skipped/errored on the client) can be
    traced end-to-end by grepping logs for that ID. See chat/push_api.py's
    PushNotificationAckView for the client-side "it was actually shown" half.
    """
    notification_id = uuid.uuid4().hex
    notification = {'notification_id': notification_id, 'title': title, 'body': body, 'icon': icon or _icon_url(), 'click_action': click_action, 'tag': tag, **extra}
    log.debug(f"{NOTIF_LOG_TAG} Built notification {notification_id}: tag={tag} title={title!r}")
    return notification


def _fcm_https_url(url):
    """Return an absolute HTTPS URL accepted by Firebase Webpush."""
    if url.startswith('/'):
        url = build_site_url(url)
    parsed = urlsplit(url)
    if not parsed.netloc or parsed.scheme not in ('http', 'https'):
        raise ValueError('FCM click_action must be an absolute HTTP(S) URL')
    return urlunsplit(parsed._replace(scheme='https'))


def _build_fcm_message(notification):
    """Build a Firebase `messaging.Message` from a generic notification payload."""
    fcm_notification = {**notification, 'click_action': _fcm_https_url(notification['click_action'])}
    data = {k: str(v) for k, v in fcm_notification.items()}
    return messaging.Message(
        notification=messaging.Notification(title=fcm_notification['title'], body=fcm_notification['body']),
        data=data,
        webpush=messaging.WebpushConfig(
            headers={'Urgency': 'high'},
            notification=messaging.WebpushNotification(
                title=fcm_notification['title'],
                body=fcm_notification['body'],
                icon=fcm_notification['icon'],
                badge=fcm_notification['icon'],
                tag=fcm_notification['tag'],
                require_interaction=True,
                data={k: str(v) for k, v in fcm_notification.items() if k in ('click_action', 'room_id', 'room_name', 'event_id', 'vote_id', 'citizen_id')},
            ),
            fcm_options=messaging.WebpushFCMOptions(link=fcm_notification['click_action']),
        ),
    )
