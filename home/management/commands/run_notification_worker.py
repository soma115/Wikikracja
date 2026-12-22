"""Deliver durable notification jobs from Redis Streams."""

import json
import logging
import socket
import time
from datetime import datetime

import redis
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand

from bookkeeping.services import deliver_payment_reminder_job
from core.notification_delivery import send_notification_to_all_sync
from core.notification_queue import (
    ATTEMPT_MARKER_TTL,
    CLAIM_IDLE_MS,
    DELIVERY_MARKER_TTL,
    acknowledge_notification_job,
    claim_notification_jobs,
    enqueue_failed_notification,
    ensure_notification_group,
    read_notification_jobs,
)
from core.services.notifications import notifications_unsubscribed

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
PROCESS_LOCK_SECONDS = 300


class Command(BaseCommand):
    help = "Deliver durable notification jobs queued in Redis Streams."

    def add_arguments(self, parser):
        parser.add_argument("--consumer", default=f"{socket.gethostname()}-notifications")
        parser.add_argument("--block-ms", type=int, default=5_000)
        parser.add_argument("--batch-size", type=int, default=10)
        parser.add_argument("--claim-after-ms", type=int, default=CLAIM_IDLE_MS)
        parser.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS)

    def handle(self, *args, **options):
        client = redis.Redis.from_url(settings.REDIS_HOST, decode_responses=True)
        consumer = options["consumer"]
        ensure_notification_group(client)
        log.info("Notification worker started as %s", consumer)
        try:
            while True:
                claimed = claim_notification_jobs(client, consumer, count=options["batch_size"], min_idle_ms=options["claim_after_ms"])
                fresh = read_notification_jobs(client, consumer, count=options["batch_size"], block_ms=options["block_ms"])
                for stream_id, job in [*claimed, *fresh]:
                    self._process_job(client, stream_id, job, max_attempts=options["max_attempts"])
        except KeyboardInterrupt:
            log.info("Notification worker stopped.")

    @staticmethod
    def _deliver_digest(job):
        user = get_user_model().objects.filter(pk=job["user_id"], is_active=True, uzytkownik__isnull=False).select_related("uzytkownik").first()
        status = "skipped"
        if user and user.email and user.uzytkownik.email_frequency != "never" and not notifications_unsubscribed(user):
            email = job["email"]
            message = EmailMultiAlternatives(subject=email["subject"], body=email["body"], from_email=settings.DEFAULT_FROM_EMAIL, to=[user.email], headers=email.get("headers") or {})
            if email.get("html_body"):
                message.attach_alternative(email["html_body"], "text/html")
            message.send(fail_silently=False)
            delay = settings.EMAIL_SEND_DELAY_SECONDS
            if delay > 0:
                time.sleep(delay)
            status = "sent"

        if user and hasattr(user, "uzytkownik"):
            digest_at = datetime.fromisoformat(job["digest_at"])
            profile = user.uzytkownik
            if not profile.last_email_digest_at or profile.last_email_digest_at < digest_at:
                profile.last_email_digest_at = digest_at
                profile.save(update_fields=["last_email_digest_at"])
        return status

    @staticmethod
    def _deliver_broadcast(job):
        send_notification_to_all_sync(
            job["notification"],
            ws_type=job["ws_type"],
            notification_type=job["notification_type"],
            send_push=job["send_push"],
            send_websocket=job["send_websocket"],
            recipient_ids=job["recipient_ids"],
            raise_errors=True,
        )
        return "sent"

    @staticmethod
    def _deliver_job(job):
        if job.get("decode_error") is not None:
            raise job["decode_error"]
        if job["kind"] == "email.digest":
            return Command._deliver_digest(job)
        if job["kind"] == "notification.broadcast":
            return Command._deliver_broadcast(job)
        if job["kind"] == "payment.reminder":
            return deliver_payment_reminder_job(job)
        raise ValueError(f"Unsupported notification job kind: {job['kind']}")

    @staticmethod
    def _process_job(client, stream_id, job, *, max_attempts=MAX_ATTEMPTS):
        job_id = job["job_id"]
        delivered_key = f"wikikracja:notification:delivered:{job_id}"
        attempts_key = f"wikikracja:notification:attempts:{job_id}"
        lock = client.lock(f"wikikracja:notification:lock:{job_id}", timeout=PROCESS_LOCK_SECONDS)
        if not lock.acquire(blocking=False):
            return

        try:
            started_at = time.monotonic()
            attempt_data = client.get(attempts_key)
            previous_attempts = json.loads(attempt_data).get("attempts", 0) if attempt_data else 0
            if client.exists(delivered_key):
                acknowledge_notification_job(client, stream_id)
                return

            try:
                status = Command._deliver_job(job)
                client.set(delivered_key, "1", ex=DELIVERY_MARKER_TTL)
                client.delete(attempts_key)
                acknowledge_notification_job(client, stream_id)
                duration_ms = round((time.monotonic() - started_at) * 1000)
                log.info("Notification job %s completed (kind=%s, attempts=%s, status=%s, duration_ms=%s)", job_id, job["kind"], previous_attempts + 1, status, duration_ms)
            except Exception as exc:
                attempts = previous_attempts + 1
                error_name = type(exc).__name__
                client.set(attempts_key, json.dumps({"attempts": attempts, "last_error": error_name}), ex=ATTEMPT_MARKER_TTL)
                if attempts >= max_attempts:
                    enqueue_failed_notification(client, job_id=job_id, kind=job["kind"], attempts=attempts, last_error=error_name)
                    acknowledge_notification_job(client, stream_id)
                    log.error("Notification job %s moved to failed stream after %s attempts (%s)", job_id, attempts, error_name)
                else:
                    log.warning("Notification job %s failed on attempt %s/%s (%s); leaving pending for retry", job_id, attempts, max_attempts, error_name)
        finally:
            try:
                lock.release()
            except redis.exceptions.LockError:
                pass
