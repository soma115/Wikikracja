import json
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from home.management.commands.run_notification_worker import Command
from home.notification_queue import STREAM_NAME, enqueue_email_digest
from tests.factories import UserFactory


@pytest.mark.django_db
def test_digest_enqueue_uses_stable_period_id_and_serializes_email():
    client = MagicMock()
    client.exists.side_effect = [False, True]

    with patch("home.notification_queue._redis_client", return_value=client):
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
