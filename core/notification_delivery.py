"""Transport and orchestration for push, websocket and email notifications."""

import logging
import time

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMultiAlternatives, send_mail
from django.db.utils import DatabaseError
from django.utils.translation import override
from push_notifications.models import GCMDevice

from core.notification_payloads import NOTIF_LOG_TAG, _build_fcm_message, build_notification
from core.notification_policy import get_push_event_config
from core.notification_preferences import _filter_notifiable_users, _filter_push_devices, _filter_push_devices_for_user, _push_enabled_for_user, _push_muted_for_source, _push_user_ids
from core.notification_queue import enqueue_broadcast_notification
from core.richtext import strip_tags
from core.services.notifications import notifications_unsubscribed, unsubscribe_headers
from core.utils import get_user_language

log = logging.getLogger(__name__)


def _fcm_ready():
    try:
        import firebase_admin

        return bool(firebase_admin._apps)
    except Exception:
        return False


_gcm_migrated = False


def _migrate_legacy_gcm_devices():
    """One-time conversion of legacy GCM device rows to FCM (GCM is no longer supported).

    New devices are always registered as FCM (see chat/push_api.py), so this only matters
    for rows created before that migration. Memoized per-process to avoid running this
    UPDATE on every single notification send.
    """
    global _gcm_migrated
    if _gcm_migrated:
        return
    GCMDevice.objects.filter(cloud_message_type='GCM').update(cloud_message_type='FCM')
    _gcm_migrated = True


def send_fcm_to_user_sync(user, notification, notification_type=None, source_user_id=None, push_event=None, *, raise_errors=False):
    """Send an FCM push notification to a single user's active devices."""
    notification_id = notification.get('notification_id', '?')
    if push_event:
        config = get_push_event_config(push_event)
        if not config or not config['fcm'] or (notification_type and notification_type != config['module']):
            return 0
        notification_type = config['module']
    if not _fcm_ready():
        log.warning(f"{NOTIF_LOG_TAG} FCM skipped for user {user.id} (notification_id={notification_id}): Firebase not initialized")
        return 0

    if not _push_enabled_for_user(user, notification_type):
        log.debug(f"{NOTIF_LOG_TAG} Push disabled for user {user.id} ({notification_type}), notification_id={notification_id}")
        return 0

    if _push_muted_for_source(user, source_user_id):
        log.debug(f"{NOTIF_LOG_TAG} Push muted for source user {source_user_id}, recipient {user.id}, notification_id={notification_id}")
        return 0

    _migrate_legacy_gcm_devices()
    fcm_devices = GCMDevice.objects.filter(user=user, active=True, cloud_message_type='FCM')
    fcm_devices = _filter_push_devices_for_user(user, fcm_devices)
    device_count = fcm_devices.count()
    if not device_count:
        log.debug(f"{NOTIF_LOG_TAG} No FCM devices for user {user.id}, notification_id={notification_id}")
        return 0

    try:
        message = _build_fcm_message(notification)
        log.debug(f"{NOTIF_LOG_TAG} Sending FCM notification_id={notification_id} to user {user.id} ({device_count} device(s))")
        result = fcm_devices.send_message(message)
        if result and result.success_count > 0:
            log.debug(f"{NOTIF_LOG_TAG} FCM sent {result.success_count}/{device_count} notification(s) to user {user.id}, notification_id={notification_id}")
        if result:
            for idx, resp in enumerate(result.responses):
                if not resp.success:
                    log.warning(f"{NOTIF_LOG_TAG} FCM response {idx} failed for user {user.id}, notification_id={notification_id}: {resp.exception}")
        return result.success_count if result else 0
    except Exception as e:
        log.error(f"{NOTIF_LOG_TAG} FCM failed for user {user.id}, notification_id={notification_id}: {e}", exc_info=True)
        if raise_errors:
            raise
    return 0


def send_fcm_to_all_sync(notification, user_ids=None, notification_type=None, *, raise_errors=False):
    """Broadcast an FCM push notification to all active users or a subset of user IDs."""
    notification_id = notification.get('notification_id', '?')
    if not _fcm_ready():
        log.warning(f"{NOTIF_LOG_TAG} FCM broadcast skipped (notification_id={notification_id}): Firebase not initialized")
        return 0

    if user_ids is None and notification_type:
        user_ids = _push_user_ids(notification_type)

    if user_ids is not None and not user_ids:
        log.debug(f"{NOTIF_LOG_TAG} No push recipients for notification_id={notification_id}")
        return 0

    _migrate_legacy_gcm_devices()
    try:
        qs = GCMDevice.objects.filter(user__is_active=True, active=True, cloud_message_type='FCM')
        qs = _filter_push_devices(qs)
        if user_ids is not None:
            qs = qs.filter(user_id__in=user_ids)
        if not qs.exists():
            log.debug(f"{NOTIF_LOG_TAG} No active FCM devices found (notification_id={notification_id})")
            return 0

        message = _build_fcm_message(notification)
        result = qs.send_message(message)
        if result and result.success_count > 0:
            log.debug(f"{NOTIF_LOG_TAG} FCM broadcast sent {result.success_count} notification(s), notification_id={notification_id}")
        if result:
            for idx, resp in enumerate(result.responses):
                if not resp.success:
                    log.warning(f"{NOTIF_LOG_TAG} FCM broadcast response {idx} failed, notification_id={notification_id}: {resp.exception}")
        return result.success_count if result else 0
    except DatabaseError as e:
        log.error(f"{NOTIF_LOG_TAG} FCM broadcast skipped for notification_id={notification_id} due to DB error: {e}")
        if raise_errors:
            raise
    except Exception as e:
        log.error(f"{NOTIF_LOG_TAG} FCM broadcast failed, notification_id={notification_id}: {e}", exc_info=True)
        if raise_errors:
            raise
    return 0


def send_websocket_to_user_sync(user_id, notification, ws_type='notification', notification_type=None, push_event=None, *, return_status=False, raise_errors=False):
    """Send a WebSocket notification to a single user's personal group."""
    notification_id = notification.get('notification_id', '?')
    if push_event:
        config = get_push_event_config(push_event)
        if not config or not config['websocket'] or (notification_type and notification_type != config['module']):
            return False if return_status else None
        notification_type = config['module']
    if notification_type:
        user = get_user_model().objects.filter(pk=user_id, is_active=True).first()
        if not user or not _push_enabled_for_user(user, notification_type):
            return False if return_status else None
    channel_layer = get_channel_layer()
    if channel_layer is None:
        log.warning(f"{NOTIF_LOG_TAG} Channel layer not configured; skipping WebSocket notification_id={notification_id} for user {user_id}")
        return False if return_status else None

    try:
        log.debug(f"{NOTIF_LOG_TAG} group_send notification_id={notification_id} to user_{user_id} (type={ws_type})")
        event = {"type": ws_type, "notification": notification}
        if "room_id" in notification:
            event["room_id"] = notification["room_id"]
        async_to_sync(channel_layer.group_send)(f"user_{user_id}", event)
        return True if return_status else None
    except Exception as e:
        log.warning(f"{NOTIF_LOG_TAG} WebSocket notification_id={notification_id} failed for user {user_id}: {e}")
        if raise_errors:
            raise
        return False if return_status else None


def send_payment_due_email(user, subject, body):
    if not user.email or notifications_unsubscribed(user):
        return False
    with override(get_user_language(user)):
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False, headers=unsubscribe_headers(user))
    return True


def send_payment_due_push(user, title, body, click_action, due_id, *, raise_errors=False):
    push_event = 'bookkeeping.payment_due'
    config = get_push_event_config(push_event)
    if not config:
        return False
    with override(get_user_language(user)):
        notification = build_notification(str(title), body, click_action, f'payment-due-{due_id}', payment_due_id=due_id)
    strict_options = {'raise_errors': True} if raise_errors else {}
    first_delivery_error = None
    fcm_sent = 0
    websocket_sent = False
    if config['fcm']:
        try:
            fcm_sent = send_fcm_to_user_sync(user, notification, notification_type='bookkeeping', push_event=push_event, **strict_options)
        except Exception as exc:
            if not raise_errors:
                raise
            first_delivery_error = exc
    if config['websocket']:
        try:
            websocket_sent = bool(
                send_websocket_to_user_sync(user.pk, notification, ws_type='transaction.notification', notification_type='bookkeeping', push_event=push_event, return_status=True, **strict_options)
            )
        except Exception as exc:
            if not raise_errors:
                raise
            if first_delivery_error is None:
                first_delivery_error = exc
    if raise_errors and first_delivery_error is not None:
        raise first_delivery_error
    return bool(fcm_sent or websocket_sent)


def send_websocket_to_all_sync(notification, ws_type='notification', notification_type=None, user_ids=None, *, raise_errors=False):
    """Broadcast a WebSocket notification to all active users' personal groups.

    Pass `user_ids` to reuse an already-computed set (e.g. from `send_notification_to_all_sync`)
    and skip a redundant preference lookup query.
    """
    notification_id = notification.get('notification_id', '?')
    channel_layer = get_channel_layer()
    if channel_layer is None:
        log.warning(f"{NOTIF_LOG_TAG} Channel layer not configured; skipping WebSocket broadcast, notification_id={notification_id}")
        return

    if user_ids is None:
        user_ids = _push_user_ids(notification_type)

    if user_ids is not None and not user_ids:
        log.debug(f"{NOTIF_LOG_TAG} No WebSocket recipients for notification_id={notification_id}")
        return

    User = get_user_model()
    queryset = _filter_notifiable_users(User.objects.filter(is_active=True))
    if user_ids is not None:
        queryset = queryset.filter(id__in=user_ids)
    sent = 0
    first_error = None
    for user_id in queryset.values_list('id', flat=True):
        try:
            async_to_sync(channel_layer.group_send)(f"user_{user_id}", {"type": ws_type, "notification": notification})
            sent += 1
        except Exception as e:
            log.warning(f"{NOTIF_LOG_TAG} WebSocket broadcast failed for user {user_id}, notification_id={notification_id}: {e}")
            if first_error is None:
                first_error = e
    log.debug(f"{NOTIF_LOG_TAG} WebSocket broadcast notification_id={notification_id} group_send to {sent} user(s)")
    if raise_errors and first_error is not None:
        raise first_error


def send_notification_to_all_sync(notification, ws_type='notification', notification_type=None, *, send_push=True, send_websocket=True, recipient_ids=None, raise_errors=False):
    """Send both FCM and WebSocket notifications to active users."""
    if not (send_push or send_websocket):
        return
    first_delivery_error = None
    try:
        user_ids = _push_user_ids(notification_type)
        if recipient_ids is not None:
            recipient_ids = set(recipient_ids)
            user_ids = recipient_ids if user_ids is None else user_ids & recipient_ids
        strict_options = {'raise_errors': True} if raise_errors else {}
        if send_push:
            try:
                send_fcm_to_all_sync(notification, user_ids=user_ids, **strict_options)
            except Exception as exc:
                if not raise_errors:
                    raise
                first_delivery_error = exc
        if send_websocket:
            try:
                send_websocket_to_all_sync(notification, ws_type, user_ids=user_ids, **strict_options)
            except Exception as exc:
                if not raise_errors:
                    raise
                if first_delivery_error is None:
                    first_delivery_error = exc
    except DatabaseError as e:
        log.error(f'{NOTIF_LOG_TAG} Broadcast notification skipped due to DB error: {e}')
        if raise_errors:
            raise
    except Exception as e:
        log.error(f'{NOTIF_LOG_TAG} Broadcast notification failed: {e}', exc_info=True)
        if raise_errors:
            raise
    if raise_errors and first_delivery_error is not None:
        raise first_delivery_error


def _dispatch_notification(title, body, click_action, tag, **kwargs):
    """Central helper used by domain-signal receivers to send FCM, WebSocket and/or email.

    Remaining keyword arguments are treated as extra payload keys for FCM/WebSocket
    notifications (e.g. `vote_id`, `citizen_id`).
    """
    notification_type = kwargs.pop('notification_type', None)
    push_event = kwargs.pop('push_event', None)
    recipient_ids = kwargs.pop('recipient_ids', None)
    ws_type = kwargs.pop('ws_type', 'notification')
    email_subject = kwargs.pop('email_subject', None) or title
    email_body = kwargs.pop('email_body', None) or body
    recipient_email = kwargs.pop('recipient_email', None)
    recipient_user = kwargs.pop('recipient_user', None)
    recipient_subject = kwargs.pop('recipient_subject', None)
    recipient_body = kwargs.pop('recipient_body', None)
    recipient_html_body = kwargs.pop('recipient_html_body', None)
    send_push = kwargs.pop('send_push', True)
    send_websocket = kwargs.pop('send_websocket', True)
    send_email = kwargs.pop('send_email', True)
    if push_event:
        config = get_push_event_config(push_event)
        if not config or (notification_type and notification_type != config['module']):
            send_push = send_websocket = False
        else:
            notification_type = config['module']
            send_push = send_push and config['fcm']
            send_websocket = send_websocket and config['websocket']
    transactional = kwargs.pop('transactional', False)
    if 'in_thread' in kwargs or 'daemon' in kwargs:
        raise TypeError('Fire-and-forget notification threads were removed; omit in_thread/daemon and use synchronous or queued delivery.')
    strip_html = kwargs.pop('strip_html', False)
    log_prefix = kwargs.pop('log_prefix', '')
    sleep_before = kwargs.pop('sleep_before', 0)
    raise_on_error = kwargs.pop('raise_on_error', False)
    extra = kwargs

    if strip_html:
        title = strip_tags(title)
        body = strip_tags(body)
        email_subject = strip_tags(email_subject)
        email_body = strip_tags(email_body)
        if recipient_subject:
            recipient_subject = strip_tags(recipient_subject)
        if recipient_body:
            recipient_body = strip_tags(recipient_body)

    log_tag = f"{log_prefix}{NOTIF_LOG_TAG}"

    notification = None
    if send_push or send_websocket:
        notification = build_notification(title, body, click_action, tag, **extra)
        delivery_options = {'ws_type': ws_type, 'notification_type': notification_type, 'send_push': send_push, 'send_websocket': send_websocket}
        if recipient_ids is not None:
            delivery_options['recipient_ids'] = recipient_ids
        queued = False
        if getattr(settings, 'NOTIFICATION_BROADCAST_QUEUE_ENABLED', False):
            try:
                enqueue_broadcast_notification(notification=notification, ws_type=ws_type, notification_type=notification_type, send_push=send_push, send_websocket=send_websocket, recipient_ids=recipient_ids)
                queued = True
            except Exception:
                log.error(f"{log_tag} Failed to queue broadcast notification {notification.get('notification_id', '?')}; falling back to direct delivery", exc_info=True)
        if not queued:
            send_notification_to_all_sync(notification, **delivery_options)

    if sleep_before:
        time.sleep(sleep_before)

    if send_email and recipient_email and (transactional or not notifications_unsubscribed(recipient_user)):
        subject = recipient_subject or email_subject
        message = recipient_body or email_body
        try:
            with override(get_user_language(recipient_user) if recipient_user else settings.LANGUAGE_CODE):
                mail_options = {'headers': unsubscribe_headers(recipient_user)} if not transactional and recipient_user else {}
                if recipient_html_body:
                    email_message = EmailMultiAlternatives(subject=subject, body=message, from_email=settings.DEFAULT_FROM_EMAIL, to=[recipient_email], **mail_options)
                    email_message.attach_alternative(recipient_html_body, 'text/html')
                    email_message.send(fail_silently=False)
                else:
                    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [recipient_email], fail_silently=False, **mail_options)
            log.debug(f'{log_tag} Email sent to {recipient_email}; subject: {subject}')
        except Exception as e:
            log.error(f'{log_tag} Failed to send email to {recipient_email}: {e}', exc_info=True)
            if raise_on_error:
                raise


class WikikracjaPushConfig:
    """Config adapter for django-push-notifications.

    The project uses GCMDevice.application_id only to store the PWA display mode
    (browser/standalone/minimal-ui/fullscreen). All devices share the same
    Firebase project, so this adapter ignores application_id and always returns
    the global FIREBASE_APP and FCM_MAX_RECIPIENTS from PUSH_NOTIFICATIONS_SETTINGS.
    """

    def get_firebase_app(self, application_id=None):
        return settings.PUSH_NOTIFICATIONS_SETTINGS.get("FIREBASE_APP")

    def get_max_recipients(self, application_id=None):
        return settings.PUSH_NOTIFICATIONS_SETTINGS.get("FCM_MAX_RECIPIENTS", 1000)
