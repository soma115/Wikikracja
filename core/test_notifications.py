import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from django.core.cache import cache
from django.db import DatabaseError
from push_notifications.models import GCMDevice

from core import notification_delivery as delivery
from core import notification_payloads as payloads
from core import notification_policy as policy
from core import notifications as notify
from obywatele.notification_preferences import PUSH_PREFERENCE_FIELDS

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def transport(monkeypatch):
    channel = SimpleNamespace(group_send=AsyncMock())
    mail = Mock()
    monkeypatch.setattr(delivery, '_fcm_ready', lambda: True)
    monkeypatch.setattr(delivery, '_gcm_migrated', True)
    monkeypatch.setattr(payloads, '_icon_url', lambda: '/static/test-icon.ico')
    monkeypatch.setattr(delivery, 'get_channel_layer', lambda: channel)
    monkeypatch.setattr(delivery, 'send_mail', mail)
    cache.clear()
    with patch.object(type(GCMDevice.objects.all()), 'send_message', autospec=True) as fcm:
        fcm.side_effect = lambda qs, message: SimpleNamespace(success_count=qs.count(), responses=[])
        yield SimpleNamespace(fcm=fcm, channel=channel, mail=mail)
    cache.clear()


@pytest.fixture
def users(django_user_model):
    def create(name, active=True, **preferences):
        user = django_user_model.objects.create_user(username=name, is_active=active)
        for field, value in preferences.items():
            setattr(user.uzytkownik, field, value)
        user.uzytkownik.save()
        return user

    return create


@pytest.fixture
def payload():
    return notify.build_notification('Title', 'Body', 'https://example.test/vote/7', 'vote-7', vote_id=7)


def device(user, name='desktop', **kwargs):
    return GCMDevice.objects.create(user=user, name=name, registration_id=f'local-test-{user.pk}-{GCMDevice.objects.count()}', **{'active': True, 'cloud_message_type': 'FCM', **kwargs})


def test_muted_chat_source_does_not_send_push(users, payload, transport):
    sender = users('sender')
    recipient = users('recipient')
    recipient.uzytkownik.muted_push_users.add(sender)
    device(recipient)

    assert notify.send_fcm_to_user_sync(recipient, payload, 'chat', source_user_id=sender.pk) == 0
    transport.fcm.assert_not_called()


@pytest.mark.parametrize('category', ['obywatele', 'glosowania', 'chat', 'events', 'post', 'task', 'survey', 'bookkeeping'])
def test_category_selects_only_active_opted_in_users(users, payload, transport, category, django_assert_num_queries):
    field = f'push_notifications_{category}'
    enabled = users('enabled', **dict.fromkeys(PUSH_PREFERENCE_FIELDS.values(), False))
    setattr(enabled.uzytkownik, field, True)
    enabled.uzytkownik.save()
    disabled = users('disabled', **{field: False})
    inactive = users('inactive', active=False)
    for user in (enabled, disabled, inactive):
        device(user)
    assert notify._push_user_ids(category) == {enabled.pk}
    assert notify._push_enabled_for_user(enabled, category) is True
    with django_assert_num_queries(0):
        assert notify.send_fcm_to_user_sync(disabled, payload, category) == 0
    transport.fcm.assert_not_called()
    assert notify.send_fcm_to_all_sync(payload, notification_type=category) == 1
    assert set(transport.fcm.call_args.args[0].values_list('user_id', flat=True)) == {enabled.pk}


@pytest.mark.parametrize('scope', ['user', 'broadcast', 'subset'])
@pytest.mark.parametrize('phone,computer', [(True, True), (False, True), (True, False), (False, False)])
def test_device_selection_respects_owner_activity_fcm_and_type(users, payload, transport, scope, phone, computer):
    user = users('target', push_phone_enabled=phone, push_computer_enabled=computer)
    expected = set()
    for name, allowed in [('mobile', phone), ('tablet', phone), ('desktop', computer)]:
        registered = device(user, name)
        if allowed:
            expected.add(registered.pk)
    device(user, active=False)
    device(user, cloud_message_type='GCM')
    device(users('other', active=scope != 'broadcast'))
    if scope == 'user':
        count = notify.send_fcm_to_user_sync(user, payload)
    else:
        count = notify.send_fcm_to_all_sync(payload, user_ids=[user.pk] if scope == 'subset' else None)
    assert count == len(expected)
    if expected:
        transport.fcm.assert_called_once()
        assert set(transport.fcm.call_args.args[0].values_list('pk', flat=True)) == expected
    else:
        transport.fcm.assert_not_called()


@pytest.mark.parametrize('scope', ['broadcast', 'subset'])
def test_broadcast_device_preferences_are_per_owner_without_extra_queries(users, payload, transport, scope, django_assert_num_queries):
    phone = users('phone', push_computer_enabled=False)
    computer = users('computer', push_phone_enabled=False)
    disabled = users('disabled', push_phone_enabled=False, push_computer_enabled=False)
    missing = users('missing')
    missing.uzytkownik.delete()
    expected = set()
    for user in (phone, computer, disabled, missing):
        for name in ('mobile', 'tablet', 'desktop', 'unknown', '', None):
            registered = device(user, name)
            if user == missing or name in ('unknown', '', None) or (user == phone and name != 'desktop') or (user == computer and name == 'desktop'):
                expected.add(registered.pk)
    user_ids = [user.pk for user in (phone, computer, disabled, missing)] if scope == 'subset' else None
    with django_assert_num_queries(2):
        assert notify.send_fcm_to_all_sync(payload, user_ids=user_ids) == len(expected)
    transport.fcm.assert_called_once()
    assert set(transport.fcm.call_args.args[0].values_list('pk', flat=True)) == expected


def test_explicit_push_recipients_bypass_category_lookup_but_not_device_optouts(users, payload, transport):
    user = users('target', push_notifications_events=False, push_phone_enabled=False)
    expected = device(user, 'desktop')
    device(user, 'mobile')
    device(user, 'tablet')
    with patch.object(delivery, '_push_user_ids') as recipients:
        assert notify.send_fcm_to_all_sync(payload, user_ids=[user.pk], notification_type='events') == 1
    recipients.assert_not_called()
    assert set(transport.fcm.call_args.args[0].values_list('pk', flat=True)) == {expected.pk}


@pytest.mark.parametrize('selection', ['all', 'subset', 'empty'])
def test_broadcast_optional_recipients(users, payload, transport, selection, django_assert_num_queries):
    first, second, inactive = users('first'), users('second'), users('inactive', active=False)
    expected = {device(first).pk, device(second).pk}
    device(inactive)
    kwargs = {}
    if selection == 'subset':
        kwargs['user_ids'] = [first.pk, inactive.pk]
        expected = {GCMDevice.objects.get(user=first).pk}
    elif selection == 'empty':
        kwargs['user_ids'], expected = [], set()
    if expected:
        assert notify.send_fcm_to_all_sync(payload, **kwargs) == len(expected)
        assert set(transport.fcm.call_args.args[0].values_list('pk', flat=True)) == expected
    else:
        with django_assert_num_queries(0):
            assert notify.send_fcm_to_all_sync(payload, **kwargs) == 0
        transport.fcm.assert_not_called()


def test_broadcast_reuses_category_recipients_for_both_channels(users, payload):
    enabled = users('enabled')
    users('disabled', push_notifications_events=False)
    with patch.object(delivery, '_push_user_ids', wraps=notify._push_user_ids) as recipients:
        with patch.object(delivery, 'send_fcm_to_all_sync') as fcm, patch.object(delivery, 'send_websocket_to_all_sync') as ws:
            notify.send_notification_to_all_sync(payload, ws_type='event.notification', notification_type='events')
    recipients.assert_called_once_with('events')
    fcm.assert_called_once_with(payload, user_ids={enabled.pk})
    ws.assert_called_once_with(payload, 'event.notification', user_ids={enabled.pk})


def test_legacy_gcm_device_is_converted_before_first_send(users, payload, monkeypatch):
    legacy = device(users('legacy'), cloud_message_type='GCM')
    monkeypatch.setattr(delivery, '_gcm_migrated', False)
    assert notify.send_fcm_to_user_sync(legacy.user, payload) == 1
    legacy.refresh_from_db()
    assert legacy.cloud_message_type == 'FCM'
    assert delivery._gcm_migrated is True


@pytest.mark.parametrize('category', [None, '', 'unknown-category'])
def test_unspecified_categories_do_not_query_preferences(category, django_assert_num_queries):
    with django_assert_num_queries(0):
        assert notify._push_user_ids(category) is None
        assert notify._push_enabled_for_user(SimpleNamespace(), category) is True


@pytest.mark.parametrize('selection', ['category', 'subset', 'empty', 'all'])
def test_websocket_recipient_groups_and_preferences(users, payload, transport, selection):
    first = users('first')
    second = users('second', push_notifications_events=False)
    inactive = users('inactive', active=False)
    kwargs, expected = {}, {first.pk, second.pk}
    if selection == 'category':
        kwargs, expected = {'notification_type': 'events'}, {first.pk}
    elif selection == 'subset':
        kwargs, expected = {'user_ids': [second.pk, inactive.pk]}, {second.pk}
    elif selection == 'empty':
        kwargs, expected = {'user_ids': []}, set()
    notify.send_websocket_to_all_sync(payload, ws_type='event.notification', **kwargs)
    calls = transport.channel.group_send.await_args_list
    assert {call.args[0] for call in calls} == {f'user_{pk}' for pk in expected}
    assert len(calls) == len(expected)
    assert all(call.args[1] == {'type': 'event.notification', 'notification': payload} for call in calls)


def test_websocket_user_includes_room_id_for_chat_notifications(users, payload, transport):
    user = users('chat-recipient')
    notification = {**payload, 'room_id': 7}

    notify.send_websocket_to_user_sync(user.pk, notification, 'chat.notification')

    transport.channel.group_send.assert_awaited_once_with(f'user_{user.pk}', {'type': 'chat.notification', 'notification': notification, 'room_id': 7})


def test_chat_websocket_respects_profile_preference(users, payload, transport):
    disabled = users('chat-disabled', push_notifications_chat=False)

    notify.send_websocket_to_user_sync(disabled.pk, payload, 'chat.notification', notification_type='chat', push_event='chat.message')

    transport.channel.group_send.assert_not_awaited()


def test_push_event_registry_starts_with_all_requested_keys(settings):
    expected = {
        'task.created',
        'task.helper_joined',
        'task.status_changed',
        'citizen.proposed',
        'citizen.accepted',
        'citizen.blocked',
        'document.created',
        'document.important_updated',
        'event.created',
        'event.updated',
        'event.starting',
        'vote.proposed',
        'vote.modified',
        'vote.argument_added',
        'vote.discussion_started',
        'vote.started',
        'vote.approved',
        'vote.rejected',
        'vote.rejected_no_signatures',
        'vote.last_day',
        'vote.buffer_restarted',
        'transaction.created',
        'transaction.updated',
        'bookkeeping.payment_due',
        'survey.created',
        'survey.updated',
        'chat.message',
        'chat.mention',
    }
    assert set(settings.PUSH_EVENTS) == expected
    assert settings.PUSH_EVENTS['vote.buffer_restarted'] == {'module': 'glosowania', 'fcm': True, 'websocket': True}
    omitted_until_enabled = {'citizen.accepted', 'citizen.blocked', 'document.important_updated', 'event.updated', 'vote.modified', 'transaction.updated', 'survey.updated'}
    assert all(settings.PUSH_EVENTS[key]['fcm'] is False and settings.PUSH_EVENTS[key]['websocket'] is False for key in omitted_until_enabled)
    assert settings.PUSH_EVENTS['vote.argument_added'] == {'module': 'glosowania', 'fcm': True, 'websocket': True}


def test_websocket_failure_does_not_skip_remaining_recipients(users, payload, transport):
    first, second = users('first'), users('second')
    transport.channel.group_send.side_effect = [RuntimeError('local channel failure'), None]
    notify.send_websocket_to_all_sync(payload)
    assert {call.args[0] for call in transport.channel.group_send.await_args_list} == {f'user_{first.pk}', f'user_{second.pk}'}
    transport.channel.group_send.reset_mock(side_effect=True)
    transport.channel.group_send.side_effect = RuntimeError('local channel failure')
    assert notify.send_websocket_to_user_sync(first.pk, payload, 'vote.notification') is None
    transport.channel.group_send.assert_awaited_once_with(f'user_{first.pk}', {'type': 'vote.notification', 'notification': payload})


def test_missing_channel_layer_skips_queries(payload, monkeypatch, django_assert_num_queries):
    monkeypatch.setattr(delivery, 'get_channel_layer', lambda: None)
    with django_assert_num_queries(0):
        assert notify.send_websocket_to_all_sync(payload, notification_type='events') is None
        assert notify.send_websocket_to_user_sync(1, payload) is None


def test_recipient_database_failure_fails_closed(payload, transport, django_user_model):
    with patch.object(django_user_model.objects, 'filter', side_effect=DatabaseError('local database failure')):
        assert notify._push_user_ids('events') == set()
        notify.send_notification_to_all_sync(payload, notification_type='events')
    transport.fcm.assert_not_called()
    transport.channel.group_send.assert_not_awaited()


@pytest.mark.parametrize('broadcast', [False, True], ids=['user', 'broadcast'])
@pytest.mark.parametrize('outcome', ['none', 'partial', 'runtime-error', 'database-error'])
def test_fcm_backend_outcomes_do_not_trigger_other_channels(users, payload, transport, broadcast, outcome):
    user = users('target')
    device(user, 'mobile')
    device(user, 'desktop')
    transport.fcm.side_effect = None
    transport.fcm.return_value = None
    if outcome == 'partial':
        transport.fcm.return_value = SimpleNamespace(success_count=1, responses=[SimpleNamespace(success=True), SimpleNamespace(success=False, exception=RuntimeError('local rejection'))])
    elif outcome.endswith('error'):
        transport.fcm.side_effect = (DatabaseError if outcome == 'database-error' else RuntimeError)('local transport failure')
    count = notify.send_fcm_to_all_sync(payload) if broadcast else notify.send_fcm_to_user_sync(user, payload)
    assert count == (1 if outcome == 'partial' else 0)
    transport.fcm.assert_called_once()
    transport.channel.group_send.assert_not_awaited()
    transport.mail.assert_not_called()


def test_dispatch_event_policy_filters_channels_and_preserves_user_preferences(users, transport, settings):
    settings.PUSH_EVENTS = {'task.created': {'module': 'task', 'fcm': True, 'websocket': False}}
    enabled = users('enabled', push_notifications_task=True)
    users('disabled', push_notifications_task=False)

    with patch.object(delivery, 'send_fcm_to_all_sync') as fcm, patch.object(delivery, 'send_websocket_to_all_sync') as websocket:
        notify._dispatch_notification('Title', 'Body', '/tasks/1/', 'task-1', push_event='task.created', send_email=False)

    fcm.assert_called_once()
    assert fcm.call_args.kwargs['user_ids'] == {enabled.pk}
    assert fcm.call_args.args[0]['title'] == 'Title'
    websocket.assert_not_called()


def test_disabled_known_push_event_does_not_send(transport, settings):
    settings.PUSH_EVENTS = {'transaction.updated': {'module': 'bookkeeping', 'fcm': False, 'websocket': False}}

    with patch.object(delivery, 'send_fcm_to_all_sync') as fcm, patch.object(delivery, 'send_websocket_to_all_sync') as websocket:
        notify._dispatch_notification('Title', 'Body', '/transactions/1/', 'transaction-1', push_event='transaction.updated', send_email=False)

    fcm.assert_not_called()
    websocket.assert_not_called()


def test_unknown_push_event_fails_closed(transport, settings):
    settings.PUSH_EVENTS = {}

    with patch.object(delivery, 'send_fcm_to_all_sync') as fcm, patch.object(delivery, 'send_websocket_to_all_sync') as websocket:
        notify._dispatch_notification('Title', 'Body', '/tasks/1/', 'task-1', push_event='task.missing', send_email=False)

    fcm.assert_not_called()
    websocket.assert_not_called()


def test_domain_handlers_use_registered_push_event_keys():
    candidate = SimpleNamespace(id=1, username='candidate', email='candidate@example.test', get_full_name=lambda: 'Candidate')
    post = SimpleNamespace(id=2, title='Document', author=None)
    event = SimpleNamespace(id=3, title='Event')
    survey = SimpleNamespace(id=4, title='Survey')
    task = SimpleNamespace(id=5, title='Task', assigned_to_id=9, status='completed', get_status_display=lambda: 'Completed')
    transaction = SimpleNamespace(id=6, get_type_display=lambda: 'Incoming', amount='12', entity=SimpleNamespace(symbol='PLN'), partner='Partner')
    helper = SimpleNamespace(id=8, username='helper', first_name='Help', last_name='Er', get_full_name=lambda: 'Help Er')
    decision = SimpleNamespace(id=10, title='Proposal')
    argument = SimpleNamespace(id=11, decyzja=decision, get_argument_type_display=lambda: 'Positive')
    cases = (
        ('citizen.proposed', lambda: notify.on_citizen_proposed(sender=None, candidate=candidate)),
        ('citizen.accepted', lambda: notify.on_citizen_accepted(sender=None, user=candidate, recipient_subject='Welcome', recipient_body='Welcome')),
        ('citizen.blocked', lambda: notify.on_citizen_blocked(sender=None, user=candidate, was_previously_active=True, title='Blocked', body='Body', click_action='/obywatele/', tag='citizen-blocked-1')),
        ('document.created', lambda: notify.on_document_created(sender=None, post=post, url='/documents/2/')),
        ('document.important_updated', lambda: notify.on_important_post_published(sender=None, post=post, url='/documents/2/', created=False)),
        ('event.created', lambda: notify.on_event_created(sender=None, event=event, url='/events/3/')),
        ('event.updated', lambda: notify.on_event_updated(sender=None, event=event, url='/events/3/')),
        ('transaction.created', lambda: notify.on_transaction_created(sender=None, transaction=transaction, url='/transactions/6/')),
        ('transaction.updated', lambda: notify.on_transaction_updated(sender=None, transaction=transaction, url='/transactions/6/')),
        ('survey.created', lambda: notify.on_survey_created(sender=None, survey=survey, url='/surveys/4/')),
        ('survey.updated', lambda: notify.on_survey_updated(sender=None, survey=survey, url='/surveys/4/')),
        ('vote.modified', lambda: notify.on_vote_notification(sender=None, transition='modified', title='Edited', body='Body', click_action='/votes/10/', tag='vote-10')),
        ('vote.argument_added', lambda: notify.on_vote_argument_added(sender=None, argument=argument)),
        ('task.created', lambda: notify.on_task_created(sender=None, task=task, url='/tasks/5/')),
        ('task.helper_joined', lambda: notify.on_task_helper_joined(sender=None, task=task, helper=helper, coordinator_id=9)),
        ('task.status_changed', lambda: notify.on_task_status_changed(sender=None, task=task, previous_status='active')),
    )
    for event_key, handler in cases:
        with patch.object(notify, '_dispatch_notification') as dispatch:
            handler()
        assert dispatch.call_args.kwargs['push_event'] == event_key


def test_task_helper_notification_uses_initials_instead_of_full_name():
    helper = SimpleNamespace(id=8, username='helper', first_name='Jan', last_name='Kowalski', get_full_name=lambda: 'Jan Kowalski')
    task = SimpleNamespace(id=5, title='Naprawa placu')

    with patch.object(notify, '_dispatch_notification') as dispatch:
        notify.on_task_helper_joined(sender=None, task=task, helper=helper, coordinator_id=9)

    body = dispatch.call_args.args[1]
    assert body.splitlines()[0] == 'JK'
    assert 'Jan Kowalski' not in body


def test_event_starting_notification_converts_html_body_to_plain_text():
    event = SimpleNamespace(id=3, title='Forum', link='/events/3/', get_absolute_url=lambda: '/events/3/')
    body = 'Godzina: 21:00 | Opis: Oficjalna&nbsp;część<br><br>Agenda: <a href="https://example.test">dokument</a>'

    with patch.object(notify, '_dispatch_notification') as dispatch:
        notify.on_event_starting(sender=None, event=event, body=body)

    assert dispatch.call_args.args[1] == 'Godzina: 21:00 | Opis: Oficjalna część\n\nAgenda: dokument'


def test_event_starting_notification_converts_html_description_to_plain_text(monkeypatch):
    event = SimpleNamespace(
        id=3, title='Forum', link='/events/3/', start_date='21:00', place='Online', description='Agenda:<br><a href="https://example.test">dokument</a>&nbsp;— plan', get_absolute_url=lambda: '/events/3/'
    )
    monkeypatch.setattr(notify.formats, 'localize', lambda value, use_l10n: value)

    with patch.object(notify, '_dispatch_notification') as dispatch:
        notify.on_event_starting(sender=None, event=event)

    assert dispatch.call_args.args[1] == '21:00 | Online\n\nAgenda:\ndokument — plan'


@pytest.mark.parametrize('push,websocket', [(True, False), (False, True), (False, False), (True, True)])
def test_dispatch_honors_independent_channel_flags(push, websocket, transport):
    with patch.object(delivery, 'send_fcm_to_all_sync') as fcm, patch.object(delivery, 'send_websocket_to_all_sync') as ws:
        notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', send_push=push, send_websocket=websocket, send_email=False)
    assert fcm.call_count == int(push)
    assert ws.call_count == int(websocket)
    transport.mail.assert_not_called()


def test_post_update_throttle_uses_instance_namespace(settings):
    settings.NOTIFICATION_THROTTLE_SECONDS = 5400
    with patch.object(policy, 'get_site_domain', return_value='example.test'):
        assert notify._claim_post_update_notification(7) is True
        assert notify._claim_post_update_notification(7) is False
        assert notify._claim_post_update_notification(8) is True


def test_post_update_throttle_fails_open(caplog):
    with caplog.at_level('WARNING', logger='core.notification_policy'), patch.object(policy.cache, 'add', side_effect=RuntimeError('cache unavailable')):
        assert notify._claim_post_update_notification(7) is True
    assert 'cache unavailable' in caplog.text


def test_updated_post_notification_is_sent_once_per_throttle_window(transport):
    post = SimpleNamespace(id=7, title='Post title', author=None)
    with patch.object(policy, 'get_site_domain', return_value='example.test'), patch.object(notify, '_dispatch_notification') as dispatch:
        notify.on_important_post_published(sender=None, post=post, url='https://example.test/post/7', created=False)
        notify.on_important_post_published(sender=None, post=post, url='https://example.test/post/7', created=False)
    dispatch.assert_called_once()
    assert dispatch.call_args.args[1].startswith('Post title\n')
    assert dispatch.call_args.args[2:] == ('https://example.test/post/7', 'post-7')
    assert dispatch.call_args.kwargs['push_event'] == 'document.important_updated'


@pytest.mark.parametrize('entrypoint', ['sync', 'dispatch'])
@pytest.mark.parametrize('push,websocket', [(True, False), (False, True), (False, False), (True, True)])
def test_channel_flags_reach_transports_and_skip_unused_recipient_queries(users, payload, transport, entrypoint, push, websocket, django_assert_num_queries):
    user = users('target')
    device(user)
    options = {'send_push': push, 'send_websocket': websocket, 'notification_type': 'events', 'ws_type': 'event.notification'}
    with patch.object(delivery, '_push_user_ids', wraps=notify._push_user_ids) as recipients:
        expected_queries = 1 + 2 * int(push) + int(websocket) if push or websocket else 0
        if push and entrypoint == 'dispatch':
            expected_queries += 1
        with django_assert_num_queries(expected_queries):
            if entrypoint == 'sync':
                notify.send_notification_to_all_sync(payload, **options)
            else:
                notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', send_email=False, **options)
    if push or websocket:
        recipients.assert_called_once_with('events')
    else:
        recipients.assert_not_called()
    assert transport.fcm.call_count == int(push)
    assert transport.channel.group_send.await_count == int(websocket)
    if push:
        assert set(transport.fcm.call_args.args[0].values_list('user_id', flat=True)) == {user.pk}
    if websocket:
        assert transport.channel.group_send.await_args.args[0] == f'user_{user.pk}'
    transport.mail.assert_not_called()


def test_dispatch_forwards_delivery_options_without_leaking_them():
    with patch.object(delivery, 'send_notification_to_all_sync') as sync:
        notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', notification_type='glosowania', ws_type='vote.notification', send_email=False, vote_id=7)
    sync.assert_called_once()
    payload = sync.call_args.args[0]
    expected = {'ws_type': 'vote.notification', 'notification_type': 'glosowania', 'send_push': True, 'send_websocket': True}
    assert sync.call_args.kwargs == expected
    assert set(payload) == {'notification_id', 'title', 'body', 'icon', 'click_action', 'tag', 'vote_id'}
    assert json.loads(json.dumps(payload)) == payload


@pytest.mark.parametrize('options', [{'in_thread': True}, {'daemon': False}])
def test_dispatch_rejects_removed_fire_and_forget_options(options):
    with pytest.raises(TypeError, match='Fire-and-forget notification threads were removed'):
        notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', send_email=False, **options)


@pytest.mark.parametrize(
    'overrides,expected',
    [
        ({}, ('Title', 'Body')),
        ({'email_subject': 'Email title', 'email_body': 'Email body'}, ('Email title', 'Email body')),
        ({'email_body': 'Fallback', 'recipient_subject': 'Recipient', 'recipient_body': 'Private'}, ('Recipient', 'Private')),
    ],
)
def test_email_only_dispatch_overrides_and_recipient(overrides, expected, transport, settings):
    notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', send_push=False, send_websocket=False, recipient_email='recipient@example.test', **overrides)
    transport.mail.assert_called_once_with(*expected, settings.DEFAULT_FROM_EMAIL, ['recipient@example.test'], fail_silently=False)
    transport.fcm.assert_not_called()
    transport.channel.group_send.assert_not_awaited()


@pytest.mark.parametrize('send_email,recipient', [(False, 'recipient@example.test'), (True, None)])
def test_email_requires_enabled_channel_and_explicit_recipient(transport, send_email, recipient):
    notify._dispatch_notification('Title', 'Body', '/', 'email', send_push=False, send_websocket=False, send_email=send_email, recipient_email=recipient)
    transport.mail.assert_not_called()


def test_email_dispatch_includes_html_alternative(transport, settings):
    with patch.object(delivery, 'EmailMultiAlternatives') as email_class:
        notify._dispatch_notification('Title', 'Body', '/', 'email', send_push=False, send_websocket=False, recipient_email='recipient@example.test', recipient_html_body='<p>Body</p>')

    email_class.assert_called_once_with(subject='Title', body='Body', from_email=settings.DEFAULT_FROM_EMAIL, to=['recipient@example.test'])
    email_message = email_class.return_value
    email_message.attach_alternative.assert_called_once_with('<p>Body</p>', 'text/html')
    email_message.send.assert_called_once_with(fail_silently=False)
    transport.mail.assert_not_called()


@pytest.mark.parametrize('raise_on_error', [False, True])
def test_email_backend_failure_respects_raise_on_error(transport, raise_on_error):
    transport.mail.side_effect = RuntimeError('local email failure')
    options = {'send_push': False, 'send_websocket': False, 'recipient_email': 'recipient@example.test', 'raise_on_error': raise_on_error}
    if raise_on_error:
        with pytest.raises(RuntimeError, match='local email failure'):
            notify._dispatch_notification('Title', 'Body', '/', 'email', **options)
    else:
        assert notify._dispatch_notification('Title', 'Body', '/', 'email', **options) is None
    transport.mail.assert_called_once()
    transport.fcm.assert_not_called()
    transport.channel.group_send.assert_not_awaited()


def test_payment_due_email_uses_existing_unsubscribe_contract(users, transport, settings):
    user = users('payment-email')
    user.email = 'payment@example.test'
    user.save(update_fields=['email'])
    settings.DEFAULT_FROM_EMAIL = 'no-reply@example.test'
    with patch.object(delivery, 'notifications_unsubscribed', return_value=False), patch.object(delivery, 'unsubscribe_headers', return_value={'List-Unsubscribe': '<https://example.test/unsubscribe>'}):
        assert notify.send_payment_due_email(user, 'Payment due', 'Please pay.')

    transport.mail.assert_called_once_with(
        'Payment due', 'Please pay.', 'no-reply@example.test', ['payment@example.test'], fail_silently=False, headers={'List-Unsubscribe': '<https://example.test/unsubscribe>'}
    )


def test_payment_due_email_skips_globally_unsubscribed_user(users, transport):
    user = users('payment-unsubscribed')
    user.email = 'payment@example.test'
    user.save(update_fields=['email'])
    with patch.object(delivery, 'notifications_unsubscribed', return_value=True):
        assert not notify.send_payment_due_email(user, 'Payment due', 'Please pay.')
    transport.mail.assert_not_called()


def test_payment_due_push_uses_the_targeted_bookkeeping_event(users, settings):
    user = users('payment-push')
    settings.PUSH_EVENTS = {'bookkeeping.payment_due': {'module': 'bookkeeping', 'fcm': True, 'websocket': True}}
    with patch.object(delivery, 'send_fcm_to_user_sync', return_value=1) as send_fcm, patch.object(delivery, 'send_websocket_to_user_sync', return_value=True) as send_websocket:
        assert notify.send_payment_due_push(user, 'Payment due', 'Please pay.', '/bookkeeping/payment-due/7/', 7)

    send_fcm.assert_called_once()
    notification = send_fcm.call_args.args[1]
    assert notification['click_action'] == '/bookkeeping/payment-due/7/'
    assert notification['payment_due_id'] == 7
    send_websocket.assert_called_once_with(user.pk, notification, ws_type='transaction.notification', notification_type='bookkeeping', push_event='bookkeeping.payment_due', return_status=True)


@pytest.mark.parametrize(
    'url,expected', [('http://example.test/vote/7', 'https://example.test/vote/7'), ('https://example.test/vote/7', 'https://example.test/vote/7'), ('/vote/7', 'https://example.test/vote/7')]
)
def test_fcm_click_action_is_normalized_to_absolute_https(url, expected, monkeypatch):
    monkeypatch.setattr(payloads, 'build_site_url', lambda path: f'https://example.test{path}')
    assert notify._fcm_https_url(url) == expected


def test_fcm_payload_stringifies_metadata_without_adding_identity(payload):
    original = payload.copy()
    message = notify._build_fcm_message(payload)
    assert message.data == {key: str(value) for key, value in original.items()}
    assert message.webpush.notification.data == {'click_action': 'https://example.test/vote/7', 'vote_id': '7'}
    assert message.webpush.fcm_options.link == 'https://example.test/vote/7'
    assert payload == original
    assert set(message.data) == {'notification_id', 'title', 'body', 'icon', 'click_action', 'tag', 'vote_id'}


def test_dispatch_queues_broadcast_when_enabled(settings, transport):
    settings.NOTIFICATION_BROADCAST_QUEUE_ENABLED = True

    with patch.object(delivery, 'enqueue_broadcast_notification') as enqueue, patch.object(delivery, 'send_notification_to_all_sync') as sync:
        notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', send_email=False, notification_type='glosowania', ws_type='vote.notification', recipient_ids={7}, vote_id=7)

    enqueue.assert_called_once()
    options = enqueue.call_args.kwargs
    assert options['ws_type'] == 'vote.notification'
    assert options['notification_type'] == 'glosowania'
    assert options['send_push'] is True
    assert options['send_websocket'] is True
    assert options['recipient_ids'] == {7}
    assert options['notification']['tag'] == 'vote-7'
    assert options['notification']['vote_id'] == 7
    sync.assert_not_called()


def test_dispatch_falls_back_to_direct_delivery_when_broadcast_queue_fails(settings, transport):
    settings.NOTIFICATION_BROADCAST_QUEUE_ENABLED = True

    with patch.object(delivery, 'enqueue_broadcast_notification', side_effect=RuntimeError('Redis unavailable')), patch.object(delivery, 'send_notification_to_all_sync') as sync:
        notify._dispatch_notification('Title', 'Body', '/vote/7', 'vote-7', send_email=False, notification_type='glosowania', ws_type='vote.notification')

    sync.assert_called_once()


def test_strict_websocket_broadcast_attempts_all_recipients_before_raising(users, payload, transport):
    users('first')
    users('second')
    transport.channel.group_send.side_effect = [RuntimeError('local channel failure'), None]

    with pytest.raises(RuntimeError, match='local channel failure'):
        notify.send_websocket_to_all_sync(payload, ws_type='event.notification', raise_errors=True)

    assert transport.channel.group_send.await_count == 2


def test_strict_fcm_broadcast_reraises_transport_failure(users, payload, transport):
    user = users('target')
    device(user)
    transport.fcm.side_effect = RuntimeError('FCM unavailable')

    with pytest.raises(RuntimeError, match='FCM unavailable'):
        notify.send_fcm_to_all_sync(payload, raise_errors=True)


def test_strict_broadcast_attempts_websocket_even_when_fcm_fails(users, payload, transport):
    user = users('target')
    device(user)
    transport.fcm.side_effect = RuntimeError('FCM unavailable')

    with pytest.raises(RuntimeError, match='FCM unavailable'):
        notify.send_notification_to_all_sync(payload, ws_type='event.notification', raise_errors=True)

    transport.fcm.assert_called_once()
    transport.channel.group_send.assert_awaited_once()


def test_strict_payment_due_push_attempts_websocket_even_when_fcm_fails(users, settings):
    user = users('strict-payment-push')
    settings.PUSH_EVENTS = {'bookkeeping.payment_due': {'module': 'bookkeeping', 'fcm': True, 'websocket': True}}
    with patch.object(delivery, 'send_fcm_to_user_sync', side_effect=RuntimeError('FCM unavailable')) as send_fcm, patch.object(delivery, 'send_websocket_to_user_sync', return_value=True) as send_websocket:
        with pytest.raises(RuntimeError, match='FCM unavailable'):
            notify.send_payment_due_push(user, 'Payment due', 'Please pay.', '/bookkeeping/payment-due/7/', 7, raise_errors=True)

    assert send_fcm.call_args.kwargs['raise_errors'] is True
    assert send_websocket.call_args.kwargs['raise_errors'] is True
    send_websocket.assert_called_once()
