"""Digest-specific enqueueing on the shared non-chat notification queue."""

from __future__ import annotations

import json

from core.notification_queue import STREAM_NAME, enqueue_notification_job

__all__ = ["STREAM_NAME", "enqueue_email_digest"]


def enqueue_email_digest(*, user_id, subject, body, html_body, headers, digest_at, period_key):
    """Persist a fully rendered digest; stable IDs make scheduler re-runs safe."""
    job_id = f"digest:{user_id}:{period_key}"
    return enqueue_notification_job(
        job_id=job_id,
        kind="email.digest",
        fields={"user_id": str(user_id), "digest_at": digest_at, "email": json.dumps({"subject": subject, "body": body, "html_body": html_body, "headers": headers}, separators=(",", ":"))},
    )
