"""Tests for the referendum-closing behaviour of `python manage.py vote`.

Focused on the anonymization fix: votes buffered outside the DB while the
referendum is open must only be written to VoteCode - shuffled, and tallied
into za/przeciw - once the referendum closes.
"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.db import OperationalError
from django.utils import timezone
from django.utils.translation import gettext as _

from glosowania.models import Decyzja, KtoJuzGlosowal, ReferendumEffect, VoteCode, ZebranePodpisy
from site_settings.models import SiteParameters


@pytest.fixture(autouse=True)
def vote_buffer_effects():
    with patch('glosowania.management.commands.vote.acknowledge_claimed_votes', return_value=True), patch('glosowania.management.commands.vote.clear_pending_votes', return_value=1):
        yield


@pytest.mark.django_db
def test_closing_referendum_reveals_shuffled_votes_and_tallies_them(sample_users, settings):
    settings.SITE_PROTOCOL = 'https'
    author = sample_users[0]
    today = timezone.localdate()

    decyzja = Decyzja.objects.create(
        title='Referendum Bill',
        tresc='Test law text',
        kara='Test penalty',
        author=author,
        status=Decyzja.Status.REFERENDUM,
        path='Proposition',
        data_referendum_start=today - timedelta(days=4),
        data_referendum_stop=today - timedelta(days=1),
    )

    for voter in sample_users[:3]:
        KtoJuzGlosowal.objects.create(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter)

    pending_votes = [{'code': 'aaaaa', 'vote': True}, {'code': 'bbbbb', 'vote': True}, {'code': 'ccccc', 'vote': False}]

    # Nothing revealed yet while the referendum was open.
    assert VoteCode.objects.filter(project=decyzja).count() == 0
    assert decyzja.za == 0
    assert decyzja.przeciw == 0

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=list(pending_votes)) as mock_claim,
        patch('core.notification_delivery.send_notification_to_all_sync') as send_notification,
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    mock_claim.assert_called_once_with(decyzja.id)
    notification = send_notification.call_args.args[0]
    assert notification['click_action'].startswith('https://')

    decyzja.refresh_from_db()
    assert decyzja.status == Decyzja.Status.APPROVED
    assert decyzja.za == 2
    assert decyzja.przeciw == 1

    codes = set(VoteCode.objects.filter(project=decyzja).values_list('code', flat=True))
    assert codes == {'aaaaa', 'bbbbb', 'ccccc'}


@pytest.mark.django_db
def test_closing_referendum_rejects_when_no_votes_cast(sample_users):
    author = sample_users[0]
    today = timezone.localdate()

    decyzja = Decyzja.objects.create(
        title='Unpopular Bill',
        tresc='Test law text',
        kara='Test penalty',
        author=author,
        status=Decyzja.Status.REFERENDUM,
        path='Proposition',
        data_referendum_start=today - timedelta(days=4),
        data_referendum_stop=today - timedelta(days=1),
    )

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=[]),
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    decyzja.refresh_from_db()
    assert decyzja.status == Decyzja.Status.REJECTED
    assert decyzja.data_odrzucenia == today
    assert decyzja.za == 0
    assert decyzja.przeciw == 0
    assert VoteCode.objects.filter(project=decyzja).count() == 0


@pytest.mark.django_db
def test_proposal_rejected_for_missing_signatures_records_rejection_date(sample_users):
    author = sample_users[0]
    today = timezone.localdate()
    parameters = SiteParameters.get()
    decision = Decyzja.objects.create(title='Unsigned proposal', tresc='x', author=author, path='Proposition')
    Decyzja.objects.filter(pk=decision.pk).update(data_powstania=today - timedelta(days=parameters.czas_na_zebranie_podpisow))

    with patch('core.notification_delivery.send_notification_to_all_sync'), patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'):
        call_command('vote')

    decision.refresh_from_db()
    assert decision.status == Decyzja.Status.REJECTED
    assert decision.data_odrzucenia == today


@pytest.mark.django_db
def test_discussion_started_email_mentions_arguments(sample_users):
    author = sample_users[0]
    parameters = SiteParameters.get()
    decision = Decyzja.objects.create(title='Discussion proposal', tresc='Text', author=author, status=Decyzja.Status.PROPOSITION)
    ZebranePodpisy.objects.create(projekt=decision, podpis_uzytkownika=author)
    Decyzja.objects.filter(pk=decision.pk).update(ile_osob_podpisalo=parameters.wymaganych_podpisow, data_ostatniej_modyfikacji=timezone.now() - timedelta(days=Decyzja.DISCUSSION_FREEZE_PERIOD_DAYS + 1))

    with patch('glosowania.management.commands.vote.vote_state_changed.send') as send_state_changed, patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'):
        call_command('vote')

    decision.refresh_from_db()
    assert decision.status == Decyzja.Status.DISCUSSION
    notification = send_state_changed.call_args.kwargs
    assert notification['transition'] == 'discussion_started'
    assert notification['email_body'] == _('{title} has entered the discussion stage.\nYou can now add arguments for and against it.\nYou can read it here: {url}').format(
        title=decision.title, url=notification['click_action']
    )
    assert notification['click_action'].endswith(f'/glosowania/details/{decision.pk}')


@pytest.mark.django_db
def test_closing_referendum_restarts_on_buffer_mismatch(sample_users, caplog):
    """If fewer (or more) votes come back from the buffer than KtoJuzGlosowal
    recorded voters, some votes were lost (e.g. the vote storage service
    restarted). Instead of tallying a wrong/partial result, the referendum
    must restart from scratch: no result is recorded, everyone is cleared
    from the who-voted list so they can vote again, and the voting window
    is reset to a full new period."""
    author = sample_users[0]
    today = timezone.localdate()

    decyzja = Decyzja.objects.create(
        title='Referendum Bill',
        tresc='Test law text',
        kara='Test penalty',
        author=author,
        status=Decyzja.Status.REFERENDUM,
        path='Proposition',
        data_referendum_start=today - timedelta(days=4),
        data_referendum_stop=today - timedelta(days=1),
    )
    for voter in sample_users[:2]:
        KtoJuzGlosowal.objects.create(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=voter)

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=[{'code': 'aaaaa', 'vote': True}]),
        patch('core.notification_delivery.send_notification_to_all_sync') as send_notification,
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
        caplog.at_level('WARNING'),
    ):
        call_command('vote')

    assert any('vote buffer' in message.lower() for message in caplog.messages)
    send_notification.assert_called_once()
    notification = send_notification.call_args.args[0]
    assert str(_('please vote again')) in notification['body']
    restart_stop = today + timedelta(days=SiteParameters.get().czas_trwania_referendum)
    assert str(restart_stop) in notification['body']
    assert notification['click_action'].endswith(f'/glosowania/details/{decyzja.pk}')
    assert notification['vote_id'] == decyzja.pk
    assert send_notification.call_args.kwargs['notification_type'] == 'glosowania'
    assert send_notification.call_args.kwargs['send_push'] is True
    assert send_notification.call_args.kwargs['send_websocket'] is True

    decyzja.refresh_from_db()
    # No result was ever tallied or revealed.
    assert decyzja.status == Decyzja.Status.REFERENDUM
    assert decyzja.za == 0
    assert decyzja.przeciw == 0
    assert VoteCode.objects.filter(project=decyzja).count() == 0
    # Nobody is marked as having voted anymore - everyone can vote again.
    assert KtoJuzGlosowal.objects.filter(projekt=decyzja).count() == 0
    # The voting window restarts from today for a full new period.
    assert decyzja.data_referendum_start == today
    assert decyzja.data_referendum_stop > today
    assert decyzja.referendum_restart_count == 1


def _create_expired_referendum(author, **overrides):
    today = timezone.localdate()
    values = {
        'title': 'P1a referendum',
        'tresc': 'Test law text',
        'kara': 'Test penalty',
        'author': author,
        'status': Decyzja.Status.REFERENDUM,
        'path': 'Proposition',
        'data_referendum_start': today - timedelta(days=4),
        'data_referendum_stop': today - timedelta(days=1),
    }
    values.update(overrides)
    return Decyzja.objects.create(**values)


def _record_voters(decyzja, users):
    for user in users:
        KtoJuzGlosowal.objects.create(projekt=decyzja, ktory_uzytkownik_juz_zaglosowal=user)


@pytest.mark.django_db
def test_sql_failure_after_vote_buffer_claim_preserves_buffer(sample_users):
    decyzja = _create_expired_referendum(sample_users[0])
    _record_voters(decyzja, sample_users[:2])
    buffered_votes = [{'code': 'aaaaa', 'vote': True}, {'code': 'bbbbb', 'vote': False}]

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=buffered_votes),
        patch('glosowania.management.commands.vote.acknowledge_claimed_votes') as acknowledge,
        patch.object(VoteCode.objects, 'bulk_create', side_effect=OperationalError('forced SQLite failure')),
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    decyzja.refresh_from_db()
    assert decyzja.status == Decyzja.Status.REFERENDUM
    assert VoteCode.objects.filter(project=decyzja).count() == 0
    assert ReferendumEffect.objects.filter(decision=decyzja).count() == 0
    acknowledge.assert_not_called()


@pytest.mark.django_db
def test_bulk_create_failure_rolls_back_partial_referendum_result(sample_users):
    decyzja = _create_expired_referendum(sample_users[0])
    _record_voters(decyzja, sample_users[:2])
    pending_votes = [{'code': 'aaaaa', 'vote': True}, {'code': 'bbbbb', 'vote': False}]
    original_bulk_create = VoteCode.objects.bulk_create

    def create_then_fail(objects, *args, **kwargs):
        original_bulk_create(objects, *args, **kwargs)
        raise OperationalError('forced failure after insert')

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=pending_votes),
        patch.object(VoteCode.objects, 'bulk_create', side_effect=create_then_fail),
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    decyzja.refresh_from_db()
    assert decyzja.status == Decyzja.Status.REFERENDUM
    assert decyzja.za == 0
    assert decyzja.przeciw == 0
    assert VoteCode.objects.filter(project=decyzja).count() == 0
    assert KtoJuzGlosowal.objects.filter(projekt=decyzja).count() == 2


@pytest.mark.django_db
def test_repeating_referendum_closure_does_not_duplicate_vote_codes(sample_users):
    decyzja = _create_expired_referendum(sample_users[0])
    _record_voters(decyzja, sample_users[:2])
    pending_votes = [{'code': 'aaaaa', 'vote': True}, {'code': 'bbbbb', 'vote': True}]

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=pending_votes) as claim_votes,
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')
        call_command('vote')

    decyzja.refresh_from_db()
    assert decyzja.status == Decyzja.Status.APPROVED
    assert VoteCode.objects.filter(project=decyzja).count() == 2
    assert set(VoteCode.objects.filter(project=decyzja).values_list('code', flat=True)) == {'aaaaa', 'bbbbb'}
    claim_votes.assert_called_once_with(decyzja.id)


@pytest.mark.django_db
def test_failed_buffer_acknowledgement_is_recorded_and_retried(sample_users):
    decyzja = _create_expired_referendum(sample_users[0])
    _record_voters(decyzja, sample_users[:1])

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=[{'code': 'aaaaa', 'vote': True}]),
        patch('glosowania.management.commands.vote.acknowledge_claimed_votes', side_effect=[RuntimeError('forced acknowledgement failure'), True]) as acknowledge,
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

        effect = ReferendumEffect.objects.get(decision=decyzja, kind=ReferendumEffect.Kind.BUFFER_ACK)
        assert effect.applied_at is None
        assert effect.attempts == 1
        assert 'forced acknowledgement failure' in effect.last_error

        call_command('vote')

    effect.refresh_from_db()
    assert effect.applied_at is not None
    assert effect.attempts == 2
    assert effect.last_error == ''
    assert acknowledge.call_count == 2


@pytest.mark.parametrize(
    ('field_name', 'field_value', 'effect_target', 'effect_kind'),
    [
        ('proposed_parameters', {'LANGUAGE_CODE': 'pl'}, 'glosowania.management.commands.vote.apply_parameters', ReferendumEffect.Kind.PARAMETERS),
        ('proposed_brand_mark_light', 'site_branding/proposed/test.png', 'glosowania.management.commands.vote.apply_brand_mark', ReferendumEffect.Kind.BRAND_MARK),
    ],
)
@pytest.mark.django_db
def test_external_effect_failure_is_recorded_and_retried(sample_users, field_name, field_value, effect_target, effect_kind):
    decyzja = _create_expired_referendum(sample_users[0], **{field_name: field_value})
    _record_voters(decyzja, sample_users[:1])

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=[{'code': 'aaaaa', 'vote': True}]),
        patch(effect_target, side_effect=[RuntimeError('forced external effect failure'), None]) as apply_effect,
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

        decyzja.refresh_from_db()
        effect = ReferendumEffect.objects.get(decision=decyzja, kind=effect_kind)
        assert decyzja.status == Decyzja.Status.APPROVED
        assert decyzja.za == 1
        assert VoteCode.objects.filter(project=decyzja).count() == 1
        assert effect.applied_at is None
        assert effect.attempts == 1
        assert 'forced external effect failure' in effect.last_error

        call_command('vote')

    effect.refresh_from_db()
    assert effect.applied_at is not None
    assert effect.attempts == 2
    assert effect.last_error == ''
    assert apply_effect.call_count == 2


@pytest.mark.django_db
def test_failure_processing_one_decision_does_not_rollback_another(sample_users):
    broken = _create_expired_referendum(sample_users[0], title='Broken referendum')
    healthy = _create_expired_referendum(sample_users[1], title='Healthy referendum')
    _record_voters(broken, sample_users[:1])
    _record_voters(healthy, sample_users[1:2])
    pending_votes = {broken.id: [{'code': 'aaaaa', 'vote': True}], healthy.id: [{'code': 'bbbbb', 'vote': True}]}
    original_bulk_create = VoteCode.objects.bulk_create

    def fail_for_one_decision(objects, *args, **kwargs):
        objects = list(objects)
        if objects[0].project_id == broken.id:
            raise OperationalError('forced failure for one decision')
        return original_bulk_create(objects, *args, **kwargs)

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', side_effect=lambda decyzja_id: pending_votes[decyzja_id]),
        patch.object(VoteCode.objects, 'bulk_create', side_effect=fail_for_one_decision),
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    broken.refresh_from_db()
    healthy.refresh_from_db()
    assert broken.status == Decyzja.Status.REFERENDUM
    assert VoteCode.objects.filter(project=broken).count() == 0
    assert healthy.status == Decyzja.Status.APPROVED
    assert healthy.za == 1
    assert healthy.przeciw == 0
    assert list(VoteCode.objects.filter(project=healthy).values_list('code', flat=True)) == ['bbbbb']


def _png_upload(name, color):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    output = io.BytesIO()
    Image.new('RGBA', (64, 64), color).save(output, format='PNG')
    return SimpleUploadedFile(name, output.getvalue(), content_type='image/png')


@pytest.mark.django_db(transaction=True)
def test_approved_referendum_applies_both_brand_mark_variants(sample_users, settings, tmp_path):
    """Zatwierdzone referendum z dwoma wariantami logo zapisuje oba na singletonie i regeneruje derivatives."""
    settings.MEDIA_ROOT = str(tmp_path)
    decyzja = _create_expired_referendum(sample_users[0])
    decyzja.proposed_brand_mark_light.save('light.png', _png_upload('light.png', (200, 0, 0, 255)), save=True)
    decyzja.proposed_brand_mark_dark.save('dark.png', _png_upload('dark.png', (0, 0, 200, 255)), save=True)
    _record_voters(decyzja, sample_users[:1])

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=[{'code': 'aaaaa', 'vote': True}]),
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    ss = SiteParameters.get()
    assert ss.brand_mark_light and tmp_path.joinpath(ss.brand_mark_light.name).exists()
    assert ss.brand_mark_dark and tmp_path.joinpath(ss.brand_mark_dark.name).exists()
    effect = ReferendumEffect.objects.get(decision=decyzja, kind=ReferendumEffect.Kind.BRAND_MARK)
    assert effect.applied_at is not None
    for variant in ('light', 'dark'):
        assert tmp_path.joinpath('site_branding', 'derived', variant, 'favicon.ico').exists()


@pytest.mark.django_db(transaction=True)
def test_approved_referendum_with_dark_variant_only_keeps_existing_light_logo(sample_users, settings, tmp_path):
    """Warianty są niezależne: referendum zmieniające tylko wariant dark nie rusza istniejącego light."""
    settings.MEDIA_ROOT = str(tmp_path)
    ss = SiteParameters.get()
    ss.brand_mark_light.save('existing-light.png', _png_upload('existing-light.png', (0, 200, 0, 255)), save=True)
    existing_light_name = ss.brand_mark_light.name

    decyzja = _create_expired_referendum(sample_users[0])
    decyzja.proposed_brand_mark_dark.save('dark.png', _png_upload('dark.png', (0, 0, 200, 255)), save=True)
    _record_voters(decyzja, sample_users[:1])

    with (
        patch('glosowania.management.commands.vote.claim_pending_votes', return_value=[{'code': 'aaaaa', 'vote': True}]),
        patch('core.notification_delivery.send_notification_to_all_sync'),
        patch('glosowania.management.commands.vote.Room.create_all_one2one_rooms'),
    ):
        call_command('vote')

    ss.refresh_from_db()
    assert ss.brand_mark_light.name == existing_light_name
    assert ss.brand_mark_dark and tmp_path.joinpath(ss.brand_mark_dark.name).exists()
