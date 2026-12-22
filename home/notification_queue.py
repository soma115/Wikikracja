"""Redis Streams queue for durable email digest delivery."""

from __future__ import annotations

import json
import logging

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


def enqueue_email_digest(*, user_id, subject, body, html_body, headers, digest_at, period_key):
    """Persist a fully rendered digest; stable IDs make scheduler re-runs safe."""
    client = ensure_notification_group()
    job_id = f"digest:{user_id}:{period_key}"
    dedupe_key = f"wikikracja:notification:enqueued:{job_id}"
    if client.exists(dedupe_key):
        return job_id
    payload = {
        "job_id": job_id,
        "dedupe_key": job_id,
        "kind": "email.digest",
        "user_id": str(user_id),
        "digest_at": digest_at,
        "attempts": "0",
        "last_error": "",
        "email": json.dumps({"subject": subject, "body": body, "html_body": html_body, "headers": headers}, separators=(",", ":")),
    }
    add_stream_message(client, STREAM_NAME, payload, maxlen=STREAM_MAXLEN)
    client.set(dedupe_key, "1", ex=DELIVERY_MARKER_TTL, nx=True)
    return job_id


def _decode_job(fields):
    if fields.get("kind") != "email.digest":
        raise ValueError(f"Unsupported notification job kind: {fields.get('kind')}")
    email = fields.get("email", "{}")
    if isinstance(email, bytes):
        email = email.decode()
    return {
        "job_id": fields["job_id"],
        "kind": fields["kind"],
        "user_id": int(fields["user_id"]),
        "digest_at": fields["digest_at"],
        "attempts": int(fields.get("attempts", 0)),
        "last_error": fields.get("last_error", ""),
        "email": json.loads(email),
    }


def read_notification_jobs(client, consumer_name, *, count=10, block_ms=5_000):
    ensure_notification_group(client)
    entries = read_new_messages(client, STREAM_NAME, CONSUMER_GROUP, consumer_name, count=count, block_ms=block_ms)
    return [(stream_id, _decode_job(fields)) for _stream, messages in entries for stream_id, fields in messages]


def claim_notification_jobs(client, consumer_name, *, count=10, min_idle_ms=CLAIM_IDLE_MS):
    ensure_notification_group(client)
    entries = claim_idle_messages(client, STREAM_NAME, CONSUMER_GROUP, consumer_name, min_idle_ms=min_idle_ms, count=count)
    return [(stream_id, _decode_job(fields)) for stream_id, fields in entries]


def acknowledge_notification_job(client, stream_id):
    acknowledged = acknowledge_message(client, STREAM_NAME, CONSUMER_GROUP, stream_id)
    if acknowledged:
        try:
            delete_stream_message(client, STREAM_NAME, stream_id)
        except redis.RedisError:
            log.warning("Could not purge acknowledged notification stream entry %s", stream_id, exc_info=True)
    return acknowledged


def enqueue_failed_notification(client, *, job_id, kind, attempts, last_error):
    """Record only failure metadata; avoid copying private email contents to the DLQ."""
    return add_stream_message(client, FAILED_STREAM_NAME, {"job_id": job_id, "kind": kind, "attempts": str(attempts), "last_error": last_error[:500]}, maxlen=STREAM_MAXLEN)
