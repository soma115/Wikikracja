import time

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from meetings.services.presence import meeting_participants
from obywatele.services import citizens_audio_participants, update_citizens_audio_session

User = get_user_model()

ROOM_NAME = 'citizens-audio-1'


def join_voice(user, session_id, presence_key, microphone_enabled=False):
    update_citizens_audio_session(ROOM_NAME, session_id, user.pk, presence_key, True, microphone_enabled)


def set_floor(presence_key, grace_seconds=3.0):
    now = time.time()
    cache.set(f'{ROOM_NAME}:floor', {'presence_key': presence_key, 'user_id': 1, 'expires_at': now + grace_seconds, 'updated_at': now}, timeout=60)


@override_settings(LIVEKIT_INSTANCE_NUMBER='1')
class CitizensAudioParticipantsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='participant', password='pw')

    def test_empty_room_has_no_participants(self):
        self.assertEqual(citizens_audio_participants(ROOM_NAME), [])

    def test_multiple_sessions_of_one_user_merge_into_single_entry(self):
        join_voice(self.user, 'a' * 32, 'p' * 32, microphone_enabled=False)
        join_voice(self.user, 'c' * 32, 'p' * 32, microphone_enabled=True)
        participants = citizens_audio_participants(ROOM_NAME)
        self.assertEqual(len(participants), 1)
        self.assertEqual(participants[0]['user_id'], self.user.pk)
        self.assertEqual(participants[0]['presence_key'], 'p' * 32)
        self.assertTrue(participants[0]['microphone_enabled'])

    def test_expired_sessions_are_excluded(self):
        join_voice(self.user, 'a' * 32, 'p' * 32)
        sessions = cache.get(f'{ROOM_NAME}:ready-sessions')
        sessions['a' * 32]['expires_at'] = time.time() - 1
        cache.set(f'{ROOM_NAME}:ready-sessions', sessions, timeout=60)
        self.assertEqual(citizens_audio_participants(ROOM_NAME), [])


@override_settings(LIVEKIT_INSTANCE_NUMBER='1')
class MeetingParticipantsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user(username='alice', first_name='Alice', last_name='Alpha', password='pw')
        self.bob = User.objects.create_user(username='bob', first_name='Bob', last_name='Beta', password='pw')
        self.carol = User.objects.create_user(username='carol', first_name='Carol', last_name='Gamma', password='pw')

    def test_participants_carry_display_names_and_mic_state(self):
        join_voice(self.alice, 'a' * 32, '1' * 32, microphone_enabled=True)
        join_voice(self.bob, 'b' * 32, '2' * 32, microphone_enabled=False)
        participants = meeting_participants()
        by_name = {p['display_name']: p for p in participants}
        self.assertEqual(set(by_name), {'Alice Alpha', 'Bob Beta'})
        self.assertTrue(by_name['Alice Alpha']['microphone_enabled'])
        self.assertFalse(by_name['Bob Beta']['microphone_enabled'])
        self.assertFalse(by_name['Alice Alpha']['is_floor'])

    def test_floor_owner_is_marked_and_sorted_first(self):
        join_voice(self.alice, 'a' * 32, '1' * 32, microphone_enabled=True)
        join_voice(self.bob, 'b' * 32, '2' * 32, microphone_enabled=True)
        join_voice(self.carol, 'c' * 32, '3' * 32, microphone_enabled=False)
        set_floor('2' * 32)  # Bob has the floor.
        participants = meeting_participants()
        self.assertEqual(participants[0]['display_name'], 'Bob Beta')
        self.assertTrue(participants[0]['is_floor'])
        self.assertFalse(participants[1]['is_floor'])

    def test_unmuted_sort_before_listeners_within_group(self):
        join_voice(self.carol, 'c' * 32, '3' * 32, microphone_enabled=False)
        join_voice(self.bob, 'b' * 32, '2' * 32, microphone_enabled=True)
        join_voice(self.alice, 'a' * 32, '1' * 32, microphone_enabled=False)
        participants = meeting_participants()
        self.assertEqual([p['display_name'] for p in participants], ['Bob Beta', 'Alice Alpha', 'Carol Gamma'])

    def test_expired_floor_marks_nobody(self):
        join_voice(self.alice, 'a' * 32, '1' * 32, microphone_enabled=True)
        set_floor('1' * 32, grace_seconds=-1.0)
        participants = meeting_participants()
        self.assertFalse(participants[0]['is_floor'])

    def test_is_self_marks_only_the_requesting_user(self):
        join_voice(self.alice, 'a' * 32, '1' * 32)
        join_voice(self.bob, 'b' * 32, '2' * 32)
        participants = meeting_participants(self.bob)
        by_name = {p['display_name']: p for p in participants}
        self.assertTrue(by_name['Bob Beta']['is_self'])
        self.assertFalse(by_name['Alice Alpha']['is_self'])

    def test_no_raw_user_ids_in_payload(self):
        join_voice(self.alice, 'a' * 32, '1' * 32)
        for participant in meeting_participants(self.alice):
            self.assertNotIn('user_id', participant)
            self.assertNotIn('id', participant)


@override_settings(LIVEKIT_INSTANCE_NUMBER='1')
class PresenceEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.alice = User.objects.create_user(username='alice', first_name='Alice', last_name='Alpha', password='pw')

    def test_requires_login(self):
        response = self.client.get(reverse('meetings:presence'))
        self.assertEqual(response.status_code, 302)

    def test_returns_participants_for_logged_in_member(self):
        join_voice(self.alice, 'a' * 32, '1' * 32, microphone_enabled=True)
        self.client.force_login(self.alice)
        response = self.client.get(reverse('meetings:presence'))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload['participants']), 1)
        participant = payload['participants'][0]
        self.assertEqual(participant['display_name'], 'Alice Alpha')
        self.assertTrue(participant['is_self'])
        self.assertTrue(participant['microphone_enabled'])

    def test_empty_without_participants(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse('meetings:presence'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['participants'], [])
