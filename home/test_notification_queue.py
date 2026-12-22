import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from core.notification_queue import STREAM_NAME, enqueue_broadcast_notification, read_notification_jobs
from home.management.commands.run_notification_worker import Command
from home.notification_queue import enqueue_email_digest
from tests.factories import UserFactory


@pytest.mark.django_db
def test_digest_enqueue_uses_stable_period_id_and_serializes_email():
    client = MagicMock()
    client.exists.side_effect = [False, True]

    with patch("core.notification_queue._redis_client", return_value=client):
        first_id = enqueue_email_digest(
            user_id=12,
            subject="Digest",
            body="Plain",
            html_body="<p>HTML</p>",
            headers={"List-Unsubscribe": "<https://example.test/unsubscribe>"},
            digest_at="2026-09-02T08:00:00+02:00",
            period_key="2026-09-02T08:00:00+02:00",
        )
        second_id = enqueue_email_digest(user_id=12, subject="Digest", body="Plain", html_body="<p>HTML</p>", headers={}, digest_at="2026-09-02T08:00:00+02:00", period_key="2026-09-02T08:00:00+02:00")

    assert first_id == second_id == "digest:12:2026-09-02T08:00:00+02:00"
    client.xadd.assert_called_once()
    fields = client.xadd.call_args.args[1]
    assert fields["dedupe_key"] == first_id
    assert fields["kind"] == "email.digest"
    assert fields["attempts"] == "0"
    assert fields["last_error"] == ""
    assert "recipient" not in fields
    assert json.loads(fields["email"])["html_body"] == "<p>HTML</p>"
    assert client.xadd.call_args.args[0] == STREAM_NAME


@pytest.mark.django_db
def test_notification_worker_delivers_digest_and_updates_period_marker():
    user = UserFactory(username="queued-digest-user", email="queued@example.test")
    profile = user.uzytkownik
    delivered_at = timezone.now()
    job = {
        "job_id": "digest:1:period",
        "kind": "email.digest",
        "user_id": user.pk,
        "digest_at": delivered_at.isoformat(),
        "email": {"subject": "Digest", "body": "Plain", "html_body": "<p>HTML</p>", "headers": {"X-Test": "1"}},
    }
    client = MagicMock()
    client.exists.return_value = False
    client.get.return_value = None
    client.lock.return_value.acquire.return_value = True
    client.xack.return_value = 1

    with patch("home.management.commands.run_notification_worker.EmailMultiAlternatives") as mail_class, patch("home.management.commands.run_notification_worker.time.sleep"):
        Command._process_job(client, "1-0", job)

    mail_class.return_value.attach_alternative.assert_called_once_with("<p>HTML</p>", "text/html")
    assert mail_class.call_args.kwargs["to"] == [user.email]
    mail_class.return_value.send.assert_called_once_with(fail_silently=False)
    client.set.assert_any_call("wikikracja:notification:delivered:digest:1:period", "1", ex=7 * 24 * 60 * 60)
    client.xack.assert_called_once()
    client.xdel.assert_called_once()
    profile.refresh_from_db()
    assert profile.last_email_digest_at == delivered_at


@pytest.mark.django_db
def test_notification_worker_dead_letters_after_max_attempts_without_copying_email_body():
    user = UserFactory(username="failed-queued-digest", email="failed@example.test")
    job = {
        "job_id": "digest:2:period",
        "kind": "email.digest",
        "user_id": user.pk,
        "digest_at": timezone.now().isoformat(),
        "email": {"subject": "Private subject", "body": "Private digest contents", "headers": {}},
    }
    client = MagicMock()
    client.exists.return_value = False
    client.get.return_value = None
    client.lock.return_value.acquire.return_value = True

    with patch("home.management.commands.run_notification_worker.EmailMultiAlternatives") as mail_class:
        mail_class.return_value.send.side_effect = RuntimeError("SMTP error with private content")
        Command._process_job(client, "1-0", job, max_attempts=1)

    dead_letter = client.xadd.call_args.args[1]
    assert dead_letter["job_id"] == job["job_id"]
    assert dead_letter["attempts"] == "1"
    assert "Private" not in str(dead_letter)
    assert dead_letter["last_error"] == "RuntimeError"
    client.xack.assert_called_once()
    client.xdel.assert_called_once()


@pytest.mark.django_db
def test_notification_worker_leaves_retryable_failure_pending():
    user = UserFactory(username="retry-queued-digest", email="retry@example.test")
    job = {"job_id": "digest:3:period", "kind": "email.digest", "user_id": user.pk, "digest_at": timezone.now().isoformat(), "email": {"subject": "Digest", "body": "Plain", "headers": {}}}
    client = MagicMock()
    client.exists.return_value = False
    client.get.return_value = None
    client.lock.return_value.acquire.return_value = True

    with patch("home.management.commands.run_notification_worker.EmailMultiAlternatives") as mail_class:
        mail_class.return_value.send.side_effect = RuntimeError("temporary")
        Command._process_job(client, "1-0", job, max_attempts=3)

    assert client.set.call_args.args[0] == "wikikracja:notification:attempts:digest:3:period"
    client.xadd.assert_not_called()
    client.xack.assert_not_called()


@pytest.mark.django_db
def test_notification_worker_does_not_deliver_to_unsubscribed_user():
    user = UserFactory(username="unsubscribed-queued-digest", email="unsubscribed@example.test")
    job = {
        "job_id": "digest:4:period",
        "kind": "email.digest",
        "user_id": user.pk,
        "digest_at": (timezone.now() + timedelta(seconds=1)).isoformat(),
        "email": {"subject": "Digest", "body": "Plain", "headers": {}},
    }
    client = MagicMock()
    client.exists.return_value = False
    client.get.return_value = None
    client.lock.return_value.acquire.return_value = True

    with patch("home.management.commands.run_notification_worker.notifications_unsubscribed", return_value=True), patch("home.management.commands.run_notification_worker.EmailMultiAlternatives") as mail_class:
        Command._process_job(client, "1-0", job)

    mail_class.assert_not_called()
    client.xack.assert_called_once()


@pytest.mark.django_db
def test_broadcast_enqueue_serializes_notification_and_delivery_options():
    client = MagicMock()
    client.exists.return_value = False
    notification = {"notification_id": "abc123", "title": "Title", "body": "Body", "icon": "/icon.ico", "click_action": "/events/3/", "tag": "event-3", "event_id": 3}

    with patch("core.notification_queue._redis_client", return_value=client):
        job_id = enqueue_broadcast_notification(notification=notification, ws_type="event.notification", notification_type="events", send_push=True, send_websocket=False, recipient_ids={7, 3})

    assert job_id == "broadcast:abc123"
    client.xadd.assert_called_once()
    fields = client.xadd.call_args.args[1]
    assert fields["kind"] == "notification.broadcast"
    assert fields["dedupe_key"] == job_id
    assert json.loads(fields["notification"]) == notification
    assert fields["ws_type"] == "event.notification"
    assert fields["notification_type"] == "events"
    assert fields["send_push"] == "1"
    assert fields["send_websocket"] == "0"
    assert json.loads(fields["recipient_ids"]) == [3, 7]
    assert client.xadd.call_args.args[0] == STREAM_NAME


@pytest.mark.django_db
def test_notification_worker_delivers_broadcast_with_strict_transport():
    notification = {"notification_id": "broadcast-worker", "title": "Title", "body": "Body", "icon": "/icon.ico", "click_action": "/events/3/", "tag": "event-3"}
    job = {
        "job_id": "broadcast:broadcast-worker",
        "kind": "notification.broadcast",
        "notification": notification,
        "ws_type": "event.notification",
        "notification_type": "events",
        "send_push": True,
        "send_websocket": False,
        "recipient_ids": [7],
    }
    client = MagicMock()
    client.exists.return_value = False
    client.get.return_value = None
    client.lock.return_value.acquire.return_value = True
    client.xack.return_value = 1

    with patch("home.management.commands.run_notification_worker.send_notification_to_all_sync") as deliver:
        Command._process_job(client, "1-0", job)

    deliver.assert_called_once_with(notification, ws_type="event.notification", notification_type="events", send_push=True, send_websocket=False, recipient_ids=[7], raise_errors=True)
    client.set.assert_any_call("wikikracja:notification:delivered:broadcast:broadcast-worker", "1", ex=7 * 24 * 60 * 60)
    client.xack.assert_called_once()
    client.xdel.assert_called_once()


@pytest.mark.django_db
def test_notification_worker_leaves_failed_broadcast_pending_for_retry():
    job = {
        "job_id": "broadcast:retry",
        "kind": "notification.broadcast",
        "notification": {"notification_id": "retry", "title": "Title", "body": "Body"},
        "ws_type": "event.notification",
        "notification_type": "events",
        "send_push": False,
        "send_websocket": True,
        "recipient_ids": None,
    }
    client = MagicMock()
    client.exists.return_value = False
    client.get.return_value = None
    client.lock.return_value.acquire.return_value = True

    with patch("home.management.commands.run_notification_worker.send_notification_to_all_sync", side_effect=RuntimeError("channel layer unavailable")):
        Command._process_job(client, "1-0", job, max_attempts=3)

    assert client.set.call_args.args[0] == "wikikracja:notification:attempts:broadcast:retry"
    client.xadd.assert_not_called()
    client.xack.assert_not_called()


@pytest.mark.django_db
def test_read_notification_jobs_decodes_broadcast_round_trip():
    fields = {
        "job_id": "broadcast:roundtrip",
        "kind": "notification.broadcast",
        "attempts": "0",
        "last_error": "",
        "notification": json.dumps({"notification_id": "roundtrip", "title": "Title", "event_id": 3}, separators=(",", ":")),
        "ws_type": "event.notification",
        "notification_type": "events",
        "send_push": "1",
        "send_websocket": "0",
        "recipient_ids": "[3,7]",
    }
    client = MagicMock()
    client.xreadgroup.return_value = [(STREAM_NAME, [("1-0", fields)])]

    jobs = read_notification_jobs(client, "test-worker")

    assert jobs == [
        (
            "1-0",
            {
                "job_id": "broadcast:roundtrip",
                "kind": "notification.broadcast",
                "attempts": 0,
                "last_error": "",
                "notification": {"notification_id": "roundtrip", "title": "Title", "event_id": 3},
                "ws_type": "event.notification",
                "notification_type": "events",
                "send_push": True,
                "send_websocket": False,
                "recipient_ids": [3, 7],
            },
        )
    ]


@pytest.mark.django_db
def test_malformed_broadcast_job_is_dead_lettered_instead_of_stopping_worker():
    fields = {
        "job_id": "broadcast:malformed",
        "kind": "notification.broadcast",
        "attempts": "0",
        "last_error": "",
        "notification": "{not-json",
        "ws_type": "event.notification",
        "notification_type": "events",
        "send_push": "0",
        "send_websocket": "1",
        "recipient_ids": "",
    }
    read_client = MagicMock()
    read_client.xreadgroup.return_value = [(STREAM_NAME, [("1-0", fields)])]
    stream_id, job = read_notification_jobs(read_client, "test-worker")[0]

    assert stream_id == "1-0"
    assert job["job_id"] == "broadcast:malformed"
    assert isinstance(job["decode_error"], json.JSONDecodeError)

    process_client = MagicMock()
    process_client.exists.return_value = False
    process_client.get.return_value = None
    process_client.lock.return_value.acquire.return_value = True
    process_client.xack.return_value = 1

    with patch("home.management.commands.run_notification_worker.send_notification_to_all_sync") as deliver:
        Command._process_job(process_client, stream_id, job, max_attempts=1)

    deliver.assert_not_called()
    dead_letter = process_client.xadd.call_args.args[1]
    assert dead_letter["job_id"] == "broadcast:malformed"
    assert dead_letter["last_error"] == "JSONDecodeError"
    assert "{not-json" not in str(dead_letter)
    process_client.xack.assert_called_once()


@pytest.mark.django_db
def test_read_notification_jobs_decodes_payment_reminder_round_trip():
    fields = {"job_id": "payment-reminder:42:2", "kind": "payment.reminder", "attempts": "0", "last_error": "", "delivery_id": "42", "due_id": "17", "recipient_id": "9"}
    client = MagicMock()
    client.xreadgroup.return_value = [(STREAM_NAME, [("1-0", fields)])]

    jobs = read_notification_jobs(client, "test-worker")

    assert jobs == [("1-0", {"job_id": "payment-reminder:42:2", "kind": "payment.reminder", "attempts": 0, "last_error": "", "delivery_id": 42, "due_id": 17, "recipient_id": 9})]
