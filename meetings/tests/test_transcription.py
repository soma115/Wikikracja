import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from board.models import Post
from core.realtime_state_registry import collect_realtime_initial_state
from core.utils import user_display_name
from meetings.services import transcription as transcription_service
from obywatele.services import citizens_audio_room_name, update_citizens_audio_floor, update_citizens_audio_session

User = get_user_model()


class TranscriptionRealtimeRegistrationTests(TestCase):
    def test_transcription_state_is_registered_for_websocket_initial_payload(self):
        state = collect_realtime_initial_state()
        self.assertIn('transcription_state', state)
        self.assertIn('active', state['transcription_state'])


@override_settings(LIVEKIT_INSTANCE_NUMBER='23')
class TranscriptionStateTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='member')

    def _seed_ready_room(self):
        other = User.objects.create_user(username='other-member')
        room_name = citizens_audio_room_name()
        update_citizens_audio_session(room_name, 'a' * 32, self.user.pk, '1' * 32, True, False)
        update_citizens_audio_session(room_name, 'b' * 32, other.pk, '2' * 32, True, False)
        return other

    def test_state_endpoint_requires_login(self):
        self.assertEqual(self.client.get(reverse('meetings:transcription_state')).status_code, 302)

    def test_state_endpoint_includes_room_availability_without_external_asr(self):
        self._seed_ready_room()
        self.client.force_login(self.user)
        response = self.client.get(reverse('meetings:transcription_state'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['room_active'])
        self.assertEqual(response.json()['ready_account_count'], 2)
        self.assertTrue(response.json()['can_activate'])

    def test_toggle_switches_state_without_server_asr_configuration(self):
        self._seed_ready_room()
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['active'])
        self.assertEqual(response.json()['enabled_by'], self.user.pk)
        self.assertTrue(transcription_service.get_state()['active'])

        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": false}', content_type='application/json')
        self.assertFalse(response.json()['active'])
        self.assertIsNone(transcription_service.get_state()['enabled_by'])

    def test_toggle_rejects_activation_without_room_quorum(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['active'])
        self.assertFalse(response.json()['room_active'])

    def test_state_poll_auto_disables_after_ten_minutes_without_speech(self):
        self._seed_ready_room()
        transcription_service.set_active(True, self.user)
        state = cache.get(transcription_service.STATE_CACHE_KEY)
        state['enabled_at'] = (timezone.now() - timedelta(seconds=transcription_service.SILENCE_AUTO_DISABLE_SECONDS + 1)).isoformat()
        cache.set(transcription_service.STATE_CACHE_KEY, state, transcription_service.STATE_CACHE_TTL)
        self.client.force_login(self.user)

        response = self.client.get(reverse('meetings:transcription_state'))

        self.assertFalse(response.json()['active'])
        self.assertFalse(transcription_service.get_state()['active'])

    def test_legacy_audio_segment_endpoint_is_removed(self):
        self.client.force_login(self.user)
        response = self.client.post('/meetings/api/transcription/segment/', data=b'RIFF-fake', content_type='audio/wav')
        self.assertEqual(response.status_code, 404)
        legacy = self.client.post('/chat/api/transcription/segment/', data=b'RIFF-fake', content_type='audio/wav')
        self.assertEqual(legacy.status_code, 404)


@override_settings(LIVEKIT_INSTANCE_NUMBER='23')
class TranscriptionTextTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='recorder', first_name='Anna')
        self.quorum_user = User.objects.create_user(username='quorum-listener')
        self.client.force_login(self.user)
        transcription_service.set_active(True, self.user)

    def _claim_floor(self, user=None, session_id='a' * 32, presence_key='1' * 32):
        user = user or self.user
        room_name = citizens_audio_room_name()
        update_citizens_audio_session(room_name, session_id, user.pk, presence_key, True, True)
        quorum_user = self.quorum_user if user.pk != self.quorum_user.pk else self.user
        update_citizens_audio_session(room_name, 'e' * 32, quorum_user.pk, '5' * 32, True, False)
        return update_citizens_audio_floor(room_name, session_id, user.pk, presence_key, True)

    def _post_text(self, text='Dzień dobry', ts=None):
        payload = {'text': text}
        if ts is not None:
            payload['ts'] = ts
        return self.client.post(reverse('meetings:transcription_text'), data=json.dumps(payload), content_type='application/json')

    def test_text_rejected_without_floor(self):
        response = self._post_text()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error'], 'floor_required')
        self.assertFalse(Post.objects.filter(slug__startswith='transkrypcje-').exists())

    def test_text_rejected_when_another_user_holds_floor(self):
        other = User.objects.create_user(username='floor-owner')
        self._claim_floor(other, 'b' * 32, '2' * 32)
        response = self._post_text()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error'], 'floor_required')

    def test_text_appended_for_floor_owner_without_audio_storage(self):
        self._claim_floor()
        response = self._post_text('Dzień dobry')
        self.assertEqual(response.status_code, 200)
        post = Post.objects.get(slug__startswith='transkrypcje-')
        self.assertIn(f'{user_display_name(self.user)}: Dzień dobry', post.text)
        self.assertEqual(post.visibility, Post.Visibility.GROUP)
        self.assertIsNotNone(cache.get(transcription_service.LAST_SPEECH_CACHE_KEY))

    def test_text_from_recent_floor_owner_can_flush_after_release(self):
        session_id = 'c' * 32
        presence_key = '3' * 32
        self._claim_floor(session_id=session_id, presence_key=presence_key)
        update_citizens_audio_floor(citizens_audio_room_name(), session_id, self.user.pk, presence_key, False)
        response = self._post_text('Końcówka wypowiedzi')
        self.assertEqual(response.status_code, 200)

    def test_recent_floor_owner_is_rejected_if_another_user_has_taken_floor(self):
        session_id = 'c' * 32
        presence_key = '3' * 32
        self._claim_floor(session_id=session_id, presence_key=presence_key)
        update_citizens_audio_floor(citizens_audio_room_name(), session_id, self.user.pk, presence_key, False)
        other = User.objects.create_user(username='next-floor-owner')
        self._claim_floor(other, 'd' * 32, '4' * 32)
        response = self._post_text('Spóźniony tekst')
        self.assertEqual(response.status_code, 409)

    def test_text_rejected_when_transcription_is_inactive(self):
        self._claim_floor()
        transcription_service.set_active(False, self.user)
        state = cache.get(transcription_service.STATE_CACHE_KEY)
        state['disabled_at'] = (timezone.now() - timedelta(seconds=transcription_service.GRACE_SECONDS_AFTER_DISABLE + 1)).isoformat()
        cache.set(transcription_service.STATE_CACHE_KEY, state, transcription_service.STATE_CACHE_TTL)
        response = self._post_text()
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Post.objects.filter(slug__startswith='transkrypcje-').exists())

    def test_empty_or_oversized_text_is_rejected(self):
        self._claim_floor()
        self.assertEqual(self._post_text('  ').status_code, 400)
        self.assertEqual(self._post_text('x' * (transcription_service.MAX_TEXT_CHARS + 1)).status_code, 400)

    def test_timestamp_far_from_server_clock_is_ignored(self):
        self._claim_floor()
        response = self._post_text('Mowa', ts=(timezone.now() - timedelta(days=5)).timestamp())
        self.assertEqual(response.status_code, 200)
