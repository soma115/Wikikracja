"""Redis Streams queue for durable non-chat notification delivery."""

from __future__ import annotations

import json
import logging
import uuid

import redis
from django.conf import settings

from core.redis_streams import acknowledge_message, add_stream_message, claim_idle_messages, delete_stream_message, ensure_consumer_group, read_new_messages

STREAM_NAME = "wikikracja:notifications"
FAILED_STREAM_NAME = "wikikracja:notifications:failed"
CONSUMER_GROUP = "notification-workers"
STREAM_MAXLEN = 10_000
CLAIM_IDLE_MS = 60_000
DELIVERY_MARKER_TTL = 7 * 24 * 60 * 60
ATTEMPT_MARKER_TTL = 7 * 24 * 60 * 60
log = logging.getLogger(__name__)


def _redis_client():
    return redis.Redis.from_url(settings.REDIS_HOST, decode_responses=True)


def ensure_notification_group(client=None):
    client = client or _redis_client()
    return ensure_consumer_group(client, STREAM_NAME, CONSUMER_GROUP)


def enqueue_notification_job(*, job_id, kind, fields):
    """Persist one job with a best-effort enqueue dedupe marker."""
    client = ensure_notification_group()
    dedupe_key = f"wikikracja:notification:enqueued:{job_id}"
    if client.exists(dedupe_key):
        return job_id
    payload = {"job_id": job_id, "dedupe_key": job_id, "kind": kind, "attempts": "0", "last_error": "", **fields}
    add_stream_message(client, STREAM_NAME, payload, maxlen=STREAM_MAXLEN)
    client.set(dedupe_key, "1", ex=DELIVERY_MARKER_TTL, nx=True)
    return job_id


def enqueue_broadcast_notification(*, notification, ws_type, notification_type, send_push, send_websocket, recipient_ids=None):
    """Persist one low-volume FCM/WebSocket broadcast for the notification worker."""
    if not isinstance(notification, dict):
        raise TypeError("notification must be a dictionary")
    notification_id = notification.get("notification_id")
    if not notification_id:
        notification_id = uuid.uuid4().hex
        notification = {**notification, "notification_id": notification_id}
    serialized_notification = json.dumps(notification, separators=(",", ":"))
    serialized_recipient_ids = "" if recipient_ids is None else json.dumps(sorted({int(user_id) for user_id in recipient_ids}), separators=(",", ":"))
    job_id = f"broadcast:{notification_id}"
    return enqueue_notification_job(
        job_id=job_id,
        kind="notification.broadcast",
        fields={
            "notification": serialized_notification,
            "ws_type": ws_type,
            "notification_type": notification_type or "",
            "send_push": "1" if send_push else "0",
            "send_websocket": "1" if send_websocket else "0",
            "recipient_ids": serialized_recipient_ids,
        },
    )


def _json_loads(value):
    if isinstance(value, bytes):
        value = value.decode()
    return json.loads(value)


def _text(value, default=""):
    if value is None:
        return default
    if isinstance(value, bytes):
        return value.decode()
    return str(value)


def _decode_job(fields, *, fallback_job_id):
    kind = _text(fields.get("kind"))
    try:
        attempts = int(fields.get("attempts", 0))
    except (TypeError, ValueError):
        attempts = 0
    job = {"job_id": _text(fields.get("job_id")) or fallback_job_id, "kind": kind, "attempts": attempts, "last_error": _text(fields.get("last_error"))}
    try:
        if kind == "email.digest":
            job.update({"user_id": int(fields["user_id"]), "digest_at": _text(fields["digest_at"]), "email": _json_loads(fields.get("email", "{}"))})
        elif kind == "notification.broadcast":
            recipient_ids = _text(fields.get("recipient_ids"))
            job.update(
                {
                    "notification": _json_loads(fields.get("notification", "{}")),
                    "ws_type": _text(fields.get("ws_type"), "notification"),
                    "notification_type": _text(fields.get("notification_type")) or None,
                    "send_push": _text(fields.get("send_push")) == "1",
                    "send_websocket": _text(fields.get("send_websocket")) == "1",
                    "recipient_ids": None if recipient_ids == "" else [int(user_id) for user_id in _json_loads(recipient_ids)],
                }
            )
        elif kind == "payment.reminder":
            job.update({"delivery_id": int(fields["delivery_id"]), "due_id": int(fields["due_id"]), "recipient_id": int(fields["recipient_id"])})
        else:
            raise ValueError(f"Unsupported notification job kind: {kind}")
    except Exception as exc:
        job["decode_error"] = exc
    return job


def read_notification_jobs(client, consumer_name, *, count=10, block_ms=5_000):
    ensure_notification_group(client)
    entries = read_new_messages(client, STREAM_NAME, CONSUMER_GROUP, consumer_name, count=count, block_ms=block_ms)
    return [(stream_id, _decode_job(fields, fallback_job_id=stream_id)) for _stream, messages in entries for stream_id, fields in messages]


def claim_notification_jobs(client, consumer_name, *, count=10, min_idle_ms=CLAIM_IDLE_MS):
    ensure_notification_group(client)
    entries = claim_idle_messages(client, STREAM_NAME, CONSUMER_GROUP, consumer_name, min_idle_ms=min_idle_ms, count=count)
    return [(stream_id, _decode_job(fields, fallback_job_id=stream_id)) for stream_id, fields in entries]


def acknowledge_notification_job(client, stream_id):
    acknowledged = acknowledge_message(client, STREAM_NAME, CONSUMER_GROUP, stream_id)
    if acknowledged:
        try:
            delete_stream_message(client, STREAM_NAME, stream_id)
        except redis.RedisError:
            log.warning("Could not purge acknowledged notification stream entry %s", stream_id, exc_info=True)
    return acknowledged


def enqueue_failed_notification(client, *, job_id, kind, attempts, last_error):
    """Record only failure metadata; avoid copying private payloads to the DLQ."""
    return add_stream_message(client, FAILED_STREAM_NAME, {"job_id": job_id, "kind": kind, "attempts": str(attempts), "last_error": last_error[:500]}, maxlen=STREAM_MAXLEN)
