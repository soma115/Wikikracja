import asyncio
import json
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock, patch

from channels.db import database_sync_to_async
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils.translation import gettext as _

from chat.command_handlers import ChatCommandHandlers
from chat.consumers import ChatConsumer
from chat.exceptions import ClientError
from chat.message_repository import ChatMessageRepository
from chat.models import Message, Room
from chat.notifications import ChatNotificationService
from chat.reaction_repository import ChatReactionRepository
from chat.room_repository import CHAT_UNREAD_CACHE_KEY, ChatRoomRepository
from chat.services import send_message
from chat.tests.utils import make_user
from core import realtime_state_registry
from tasks.models import TaskVote
from tasks.tests.utils import make_task


class NotificationWebSocketDispatchTest(TestCase):
    async def test_transaction_notification_relays_payload(self):
        consumer = ChatConsumer()
        consumer.send_json = AsyncMock()
        notification = {'title': 'New financial transaction'}

        await consumer.transaction_notification({'notification': notification})

        consumer.send_json.assert_awaited_once_with({'notification': notification})

    async def test_audio_mute_preference_relays_to_user_session(self):
        consumer = ChatConsumer()
        consumer.send_json = AsyncMock()

        await consumer.citizens_audio_mute_updated({'muted': True})

        consumer.send_json.assert_awaited_once_with({'citizens_audio_mute': {'muted': True}})

    async def test_audio_leave_all_relays_generation_to_user_session(self):
        consumer = ChatConsumer()
        consumer.send_json = AsyncMock()

        await consumer.citizens_audio_disconnect_all({'generation': 7})

        consumer.send_json.assert_awaited_once_with({'citizens_audio_disconnect_all': {'generation': 7}})

    async def test_audio_room_state_relays_quorum_without_user_identifiers(self):
        consumer = ChatConsumer()
        consumer.send_json = AsyncMock()

        await consumer.citizens_audio_room_state_updated({'room_active': True, 'ready_account_count': 2})

        consumer.send_json.assert_awaited_once_with({'citizens_audio_room_state': {'room_active': True, 'ready_account_count': 2}})


class RealtimeGroupSubscriptionTest(TestCase):
    def setUp(self):
        self.user = make_user('realtime-groups')

    async def test_connect_joins_registered_groups_and_disconnect_leaves_them(self):
        consumer = ChatConsumer()
        consumer.scope = {'user': self.user, 'session': {}}
        consumer.channel_name = 'channel-1'
        consumer.channel_layer = SimpleNamespace(group_add=AsyncMock(), group_discard=AsyncMock(), group_send=AsyncMock())
        consumer.accept = AsyncMock()
        consumer.send_json = AsyncMock()
        consumer.record_presence = AsyncMock(return_value=None)

        online_registry = MagicMock()
        online_registry.make_offline.return_value = False
        command_handlers = MagicMock()
        command_handlers.send_online_update = AsyncMock()
        command_handlers.leave = AsyncMock()

        with (
            patch.object(ChatConsumer, 'online_registry', online_registry),
            patch('chat.consumers.ChatCommandHandlers', return_value=command_handlers),
            patch.dict(realtime_state_registry._group_providers, {'test': lambda: 'test-realtime-group'}, clear=True),
        ):
            await consumer.connect()

        self.assertEqual(consumer.realtime_groups, ('test-realtime-group',))
        consumer.channel_layer.group_add.assert_any_await(f'user_{self.user.id}', 'channel-1')
        consumer.channel_layer.group_add.assert_any_await('test-realtime-group', 'channel-1')

        with patch('chat.consumers.ChatCommandHandlers', return_value=command_handlers), patch.object(ChatConsumer, 'online_registry', online_registry):
            await consumer.disconnect(1000)

        consumer.channel_layer.group_discard.assert_any_await('test-realtime-group', 'channel-1')
        consumer.channel_layer.group_discard.assert_any_await(f'user_{self.user.id}', 'channel-1')


class InactiveWebSocketAccessTest(TestCase):
    def setUp(self):
        self.user = make_user('inactive-ws')
        self.consumer = ChatConsumer()
        self.consumer.scope = {'user': self.user, 'session': {}}
        self.consumer.close = AsyncMock()

    async def test_connect_rejects_inactive_user(self):
        await database_sync_to_async(type(self.user).objects.filter(pk=self.user.pk).update)(is_active=False)

        await self.consumer.connect()

        self.consumer.close.assert_awaited_once_with(code=4401)

    async def test_existing_connection_closes_before_sending_after_deactivation(self):
        await database_sync_to_async(type(self.user).objects.filter(pk=self.user.pk).update)(is_active=False)

        await self.consumer.send_json({'notification': 'private'})

        self.consumer.close.assert_awaited_once_with(code=4401)

    async def test_inactive_user_cannot_dispatch_commands(self):
        await database_sync_to_async(type(self.user).objects.filter(pk=self.user.pk).update)(is_active=False)

        await self.consumer.receive_json({'command': 'join', 'room': 1})

        self.consumer.close.assert_awaited_once_with(code=4401)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class PostSendProcessingUnseenTest(TestCase):
    """
    Regression tests for _dispatch_message_notifications: ensures the correct call path
    consumer.room_repo.unsee_room(room) is used, and that push_unread_count is called iff
    the receiver had previously seen the room.
    """

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.push = MagicMock()
        self.queued_notifications = []
        self.enterContext(patch('chat.notifications.enqueue_notification', side_effect=self._queue_notification))
        self.sender = make_user("sender")
        self.receiver = make_user("receiver")
        self.room = Room.objects.create(title="test-room", public=False)
        self.room.allowed.add(self.sender, self.receiver)

    def _queue_notification(self, *, user_id, room_id, notification, kind, push_event):
        user = self.receiver if user_id == self.receiver.id else MagicMock(id=user_id)
        self.queued_notifications.append((f'user_{user_id}', {'type': f'chat.{kind}', 'room_id': room_id, 'notification': notification}))
        self.push(user, notification, notification_type='chat', push_event=push_event)
        return f'test-job-{len(self.queued_notifications)}'

    def _make_receiver_consumer(self):
        consumer = MagicMock(spec=ChatConsumer)
        consumer.scope = {'user': self.receiver}
        consumer.rooms = MagicMock()
        consumer.rooms.present = MagicMock(return_value=False)
        consumer.room_repo = AsyncMock()
        consumer.room_repo.unsee_room = AsyncMock()
        consumer.push_unread_count = AsyncMock()
        consumer.send_json = AsyncMock()
        return consumer

    def _make_online_registry(self, consumer):
        registry = MagicMock()
        registry.get_online = MagicMock(return_value=[self.receiver.id])
        registry.get_consumer = MagicMock(return_value=consumer)
        return registry

    async def _run(self, receiver_consumer, text="hello", *, anonymous=False, online=True, notify_members=True):
        self.queued_notifications.clear()
        self.push.reset_mock()
        self.channel_layer = AsyncMock()
        online_registry = self._make_online_registry(receiver_consumer)
        if not online:
            online_registry.get_online.return_value = []
        with patch('chat.services.log') as log:
            await send_message(self.room, text, self.sender, anonymous=anonymous, channel_layer=self.channel_layer, online_registry=online_registry, notify_members=notify_members)
        log.error.assert_not_called()
        return self.push

    def _notifications(self):
        return [(group, event) for group, event in self.queued_notifications]

    def _room_unread_events(self):
        return [(call.args[0], call.args[1]) for call in self.channel_layer.group_send.await_args_list if call.args[1]['type'] == 'chat.room_unread']

    async def test_message_updates_per_room_unread_counter(self):
        await self._run(None)

        self.assertEqual(self._room_unread_events(), [(f'user_{self.receiver.id}', {'type': 'chat.room_unread', 'room_id': self.room.id, 'delta': 1})])

    async def test_suppressed_member_notifications_still_update_room_unread_counter(self):
        await self._run(None, notify_members=False)

        self.assertEqual(self._room_unread_events(), [(f'user_{self.receiver.id}', {'type': 'chat.room_unread', 'room_id': self.room.id, 'delta': 1})])
        self.assertEqual(self._notifications(), [])
        self.push.assert_not_called()

    async def test_seen_receiver_gets_unseen_count_and_push(self):
        """Receiver had seen the room — repo.unsee_room, push_unread_count and push must be called."""
        await database_sync_to_async(self.room.seen_by.add)(self.receiver)
        receiver = self._make_receiver_consumer()

        mock_send_push = await self._run(receiver)

        receiver.room_repo.unsee_room.assert_awaited_once_with(self.room, ANY)
        receiver.push_unread_count.assert_awaited_once()
        mock_send_push.assert_called_once()

    async def test_not_seen_receiver_skips_unseen_and_count_but_pushes(self):
        """Receiver had NOT seen the room — repo.unsee_room and push_unread_count must NOT be called, but push is still sent."""
        receiver = self._make_receiver_consumer()

        mock_send_push = await self._run(receiver)

        receiver.room_repo.unsee_room.assert_not_awaited()
        receiver.push_unread_count.assert_not_awaited()
        mock_send_push.assert_called_once()

    async def test_race_no_consumer_muted_seen_does_not_crash(self):
        """Regression: race condition where online_registry reports member as online
        but get_consumer() returns None (e.g. disconnect between registry check and lookup),
        with muted=True and seen=True. Must not reach consumer.room_repo (None → AttributeError).
        No push (muted), no crash."""
        await database_sync_to_async(self.room.seen_by.add)(self.receiver)
        await database_sync_to_async(self.room.muted_by.add)(self.receiver)

        with patch('chat.services.log') as mock_log:
            mock_send_push = await self._run(None)  # get_consumer → None

        mock_log.error.assert_not_called()  # bug: crash is swallowed into log.error
        mock_send_push.assert_not_called()  # muted → no push

    async def test_sender_is_never_notified_even_when_self_mentioned(self):
        for text in ('hello', '@sender @receiver'):
            with self.subTest(text=text):
                self.push.reset_mock()
                await self._run(None, text)
                self.push.assert_called_once()
                self.assertEqual(self.push.call_args.args[0], self.receiver)
                self.assertEqual([group for group, _ in self._notifications()], [f'user_{self.receiver.id}'])
        await database_sync_to_async(self.room.allowed.remove)(self.receiver)
        self.push.reset_mock()
        await self._run(None, '@sender')
        self.push.assert_not_called()
        self.assertEqual(self._notifications(), [])

    async def test_send_message_mentions_only_active_allowed_users_once(self):
        inactive = await database_sync_to_async(make_user)('inactive')
        outsider = await database_sync_to_async(make_user)('outsider')
        inactive.is_active = False
        await database_sync_to_async(inactive.save)(update_fields=['is_active'])
        await database_sync_to_async(self.room.allowed.add)(inactive)
        await database_sync_to_async(self.room.muted_by.add)(inactive)

        await self._run(None, f'@receiver @receiver @sender @{inactive.username} @{outsider.username} @missing')

        self.assertEqual([(group, event['type']) for group, event in self._notifications()], [(f'user_{self.receiver.id}', 'chat.mention')])
        self.push.assert_called_once()
        self.assertEqual(self.push.call_args.args[0], self.receiver)

    async def test_mention_ignores_case_and_notifies_muted_member_once(self):
        self.receiver.username = 'ReCeIvEr'
        await database_sync_to_async(self.receiver.save)(update_fields=['username'])
        await database_sync_to_async(self.room.muted_by.add)(self.receiver)

        await self._run(None, '@receiver @RECEIVER')

        self.assertEqual([(group, event['type']) for group, event in self._notifications()], [(f'user_{self.receiver.id}', 'chat.mention')])
        self.push.assert_called_once()
        self.assertEqual(self.push.call_args.args[0], self.receiver)

    async def test_anonymous_sender_hidden_in_ordinary_and_mention_ws_and_fcm(self):
        self.room.public = True
        await database_sync_to_async(self.room.save)(update_fields=['public'])
        for text, kind in (('hello', 'chat.notification'), ('@receiver', 'chat.mention')):
            with self.subTest(kind=kind):
                self.push.reset_mock()
                await self._run(None, text, anonymous=True)
                self.push.assert_called_once()
                [(group, event)] = self._notifications()
                self.assertEqual(group, f'user_{self.receiver.id}')
                self.assertEqual(event['type'], kind)
                self.assertEqual(event['room_id'], self.room.id)
                self.assertEqual(self.push.call_args.args[0], self.receiver)
                self.assertEqual(self.push.call_args.kwargs['notification_type'], 'chat')
                self.assertEqual(self.push.call_args.kwargs['push_event'], 'chat.mention' if kind == 'chat.mention' else 'chat.message')
                for payload in (event['notification'], self.push.call_args.args[1]):
                    self.assertIn('Anonymous', payload['body'])
                    self.assertNotIn(self.sender.username, json.dumps(payload))
                    self.assertEqual(payload['room_id'], self.room.id)
                    self.assertEqual(payload['tag'], f'chat-{self.room.id}')
                    self.assertIn(f'#room_id={self.room.id}', payload['click_action'])

    async def test_mention_push_title_calls_out_recipient_without_changing_chat_link(self):
        await self._run(None, 'hello')
        ordinary = self.push.call_args.args[1]
        self.push.reset_mock()

        await self._run(None, '@receiver')
        mentioned = self.push.call_args.args[1]

        self.assertNotIn(f'[{_("mentioned you")}]', ordinary['title'])
        self.assertTrue(mentioned['title'].startswith(f'[{_("mentioned you")}] '))
        self.assertEqual(mentioned['click_action'], ordinary['click_action'])
        self.assertEqual(mentioned['body'], ordinary['body'])
        self.assertEqual(self._notifications()[-1][1]['notification']['title'], mentioned['title'])

    async def test_muting_suppresses_ordinary_but_not_explicit_mentions(self):
        await database_sync_to_async(self.room.muted_by.add)(self.receiver)
        await self._run(None)
        self.push.assert_not_called()
        self.assertEqual(self._notifications(), [])

        await self._run(None, '@receiver')
        self.push.assert_called_once()
        self.assertEqual(self.push.call_args.args[0], self.receiver)
        self.assertEqual([(group, event['type']) for group, event in self._notifications()], [(f'user_{self.receiver.id}', 'chat.mention')])

    async def test_present_receiver_skip_is_delegated_to_each_ws_consumer(self):
        await database_sync_to_async(self.room.seen_by.add)(self.receiver)
        receiver = self._make_receiver_consumer()
        receiver.rooms.present.return_value = True
        for text, handler in (('hello', ChatConsumer.chat_notification), ('@receiver', ChatConsumer.chat_mention)):
            with self.subTest(text=text):
                self.push.reset_mock()
                receiver.send_json.reset_mock()
                await self._run(receiver, text)
                self.push.assert_called_once()
                [(group, event)] = self._notifications()
                self.assertEqual(group, f'user_{self.receiver.id}')
                receiver.room_repo.unsee_room.assert_not_awaited()
                receiver.push_unread_count.assert_not_awaited()
                receiver.send_json.assert_not_awaited()
                receiver.rooms.items.return_value = [self.room.id]
                await handler(receiver, event)
                receiver.send_json.assert_not_awaited()
                receiver.rooms.items.return_value = []
                await handler(receiver, event)
                receiver.send_json.assert_awaited_once_with({'notification': event['notification']})

    async def test_disconnected_consumer_race_still_dispatches_unmuted_notification(self):
        await database_sync_to_async(self.room.seen_by.add)(self.receiver)
        await self._run(None)
        self.push.assert_called_once()
        self.assertEqual(self.push.call_args.args[0], self.receiver)
        self.assertEqual([(group, event['type']) for group, event in self._notifications()], [(f'user_{self.receiver.id}', 'chat.notification')])

    async def test_offline_receiver_read_state_and_cache_invalidated_even_when_muted(self):
        await database_sync_to_async(self.room.seen_by.add)(self.sender, self.receiver)
        await database_sync_to_async(self.room.muted_by.add)(self.receiver)
        sender_key = CHAT_UNREAD_CACHE_KEY.format(user_id=self.sender.id)
        receiver_key = CHAT_UNREAD_CACHE_KEY.format(user_id=self.receiver.id)
        await database_sync_to_async(cache.set_many)({sender_key: 0, receiver_key: 0})

        await self._run(None, online=False)

        self.assertFalse(await database_sync_to_async(self.room.seen_by.filter(pk=self.receiver.pk).exists)())
        self.assertTrue(await database_sync_to_async(self.room.seen_by.filter(pk=self.sender.pk).exists)())
        self.assertIsNone(await database_sync_to_async(cache.get)(receiver_key))
        self.assertEqual(await database_sync_to_async(cache.get)(sender_key), 0)
        self.push.assert_not_called()
        self.assertEqual(self._notifications(), [])


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class MentionNotificationTest(TestCase):
    """Regression tests for _send_mention: room.name crash and room_name value."""

    def setUp(self):
        self.sender = make_user("alice")
        self.sender.first_name = "Jan"
        self.sender.last_name = "Kowalski"
        self.sender.save(update_fields=["first_name", "last_name"])
        self.receiver = make_user("bob")
        self.room = Room.objects.create(title="alice-bob", public=False)
        self.room.allowed.set([self.sender, self.receiver])

    async def test_send_mention_notification_private_room_uses_sender_initials(self):
        """Mention notifications show sender initials in the private room name and body."""
        message = await database_sync_to_async(lambda: Message.objects.create(room=self.room, sender=self.sender, text="@bob"))()
        channel_layer = AsyncMock()
        online_registry = MagicMock()
        online_registry.get_online.return_value = []
        online_registry.get_consumer.return_value = None

        with patch('chat.notifications.enqueue_notification') as enqueue:
            await ChatNotificationService(channel_layer, online_registry).dispatch_message(self.room, message, self.sender, [self.receiver])

        enqueue.assert_called_once()
        payload = enqueue.call_args.kwargs['notification']
        self.assertEqual(enqueue.call_args.kwargs['kind'], 'mention')
        self.assertEqual(payload['room_id'], self.room.id)
        self.assertEqual(payload['room_name'], 'JK')
        self.assertTrue(payload['body'].endswith('JK'))
        self.assertNotIn('Kowalski', payload['title'] + payload['body'])
        self.assertIn(f"#room_id={self.room.id}", payload['click_action'])


class BroadcastVoteUpdateTest(TestCase):
    """update_votes w pokojach zadań zawiera nicki głosujących; w innych pokojach nie."""

    def setUp(self):
        self.voter = make_user("voter")
        self.task = make_task(created_by=self.voter)
        self.task_room = self.task.chat_room
        self.plain_room = Room.objects.create(title="plain-room", public=True)

        self.msg_task = Message.objects.create(room=self.task_room, sender=self.voter, text="x")
        self.msg_task.reactions = {'upvotes': [self.voter.id]}
        self.msg_task.save(update_fields=['reactions'])

        self.msg_plain = Message.objects.create(room=self.plain_room, sender=self.voter, text="x")
        self.msg_plain.reactions = {'upvotes': [self.voter.id]}
        self.msg_plain.save(update_fields=['reactions'])

    def _handler(self):
        message_repo = SimpleNamespace(get_room_by_message=AsyncMock(side_effect=lambda message_id: self.task_room if message_id == self.msg_task.id else self.plain_room))
        reaction_repo = SimpleNamespace(get_vote_voters=AsyncMock(return_value={'upvoters': ['voter'], 'downvoters': []}))
        consumer = SimpleNamespace(scope={'user': self.voter}, message_repo=message_repo, reaction_repo=reaction_repo, channel_layer=AsyncMock())
        return ChatCommandHandlers(consumer, MagicMock())

    async def test_task_room_includes_voter_names(self):
        handler = self._handler()
        await handler._broadcast_vote_update(self.msg_task.id, 'upvote', 1, 0, True)
        group, message = handler.consumer.channel_layer.group_send.await_args.args
        self.assertEqual(group, self.task_room.group_name)
        self.assertEqual(message['update_votes']['upvoters'], ['voter'])
        self.assertEqual(message['update_votes']['downvoters'], [])

    async def test_plain_room_omits_voter_names(self):
        handler = self._handler()
        await handler._broadcast_vote_update(self.msg_plain.id, 'upvote', 1, 0, True)
        group, message = handler.consumer.channel_layer.group_send.await_args.args
        self.assertEqual(group, self.plain_room.group_name)
        self.assertNotIn('upvoters', message['update_votes'])
        self.assertNotIn('downvoters', message['update_votes'])


class TaskRoomSendPermissionTest(TestCase):
    def setUp(self):
        notification_patch = patch('core.notifications._dispatch_notification')
        notification_patch.start()
        self.addCleanup(notification_patch.stop)
        self.coordinator = make_user("task-coordinator")
        self.helper = make_user("task-helper")
        self.task = make_task(created_by=self.coordinator, assigned_to=self.coordinator, team_mode=True)
        TaskVote.objects.create(task=self.task, user=self.helper, value=TaskVote.Value.UP)
        self.room = self.task.chat_room
        self.initial_message_count = self.room.messages.count()
        self.assertTrue(self.task.is_user_helper(self.helper))
        self.assertFalse(self.task.is_user_approved(self.helper))

    async def test_send_requires_helper_approval_from_registered_task_policy(self):
        consumer = ChatConsumer.__new__(ChatConsumer)
        consumer.scope = {'user': self.helper}
        consumer.rooms = MagicMock()
        consumer.rooms.items.return_value = [self.room.id]
        consumer.channel_layer = AsyncMock()
        self.assertIsInstance(consumer.message_repo, ChatMessageRepository)
        self.assertIsInstance(consumer.room_repo, ChatRoomRepository)
        self.assertIsInstance(consumer.reaction_repo, ChatReactionRepository)
        self.assertFalse(hasattr(consumer, 'repo'))
        handler = ChatCommandHandlers(consumer, ChatConsumer.online_registry)

        with patch('chat.notifications.ChatNotificationService.dispatch_message', new_callable=AsyncMock) as notifications:
            with self.assertRaises(ClientError) as denied:
                await handler.send(self.room.id, "Helper message", False, {})

            self.assertEqual(denied.exception.code, "ACCESS_DENIED")
            self.assertEqual(await database_sync_to_async(self.room.messages.count)(), self.initial_message_count)
            consumer.channel_layer.group_send.assert_not_awaited()
            notifications.assert_not_called()

            await database_sync_to_async(self.task.approve_helper)(self.helper)
            await handler.send(self.room.id, "Helper message", False, {})
            await asyncio.sleep(0)

            self.assertEqual(await database_sync_to_async(self.room.messages.count)(), self.initial_message_count + 1)
            saved = await database_sync_to_async(self.room.messages.get)(sender=self.helper, text="Helper message")
            consumer.channel_layer.group_send.assert_awaited_once()
            group, event = consumer.channel_layer.group_send.call_args.args
            self.assertEqual(group, self.room.group_name)
            self.assertEqual(event['type'], 'chat.message')
            self.assertEqual(event['message_id'], saved.pk)
            self.assertEqual(event['room_id'], self.room.pk)
            self.assertEqual(event['user_id'], self.helper.pk)
            notifications.assert_awaited_once()
