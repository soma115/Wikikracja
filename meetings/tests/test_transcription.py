import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from board.models import Post
from core.realtime_state_registry import collect_realtime_initial_state
from core.utils import user_display_name
from meetings.services import transcription as transcription_service
from obywatele.services import citizens_audio_room_name, update_citizens_audio_session

User = get_user_model()


class TranscriptionRealtimeRegistrationTests(TestCase):
    def test_transcription_state_is_registered_for_websocket_initial_payload(self):
        state = collect_realtime_initial_state()

        self.assertIn('transcription_state', state)
        self.assertIn('active', state['transcription_state'])
        self.assertIn('asr_configured', state['transcription_state'])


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
        response = self.client.get(reverse('meetings:transcription_state'))
        self.assertEqual(response.status_code, 302)

    def test_legacy_chat_transcription_urls_remain_available(self):
        self.client.force_login(self.user)

        self.assertEqual(self.client.get('/chat/api/transcription/').status_code, 200)
        self.assertEqual(self.client.post('/chat/api/transcription/toggle/', data='{}', content_type='application/json').status_code, 400)
        self.assertEqual(self.client.post('/chat/api/transcription/segment/', data=b'RIFF-fake', content_type='audio/wav').status_code, 409)

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_state_endpoint_includes_meeting_availability(self):
        self._seed_ready_room()
        self.client.force_login(self.user)
        response = self.client.get(reverse('meetings:transcription_state'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['room_active'])
        self.assertEqual(response.json()['ready_account_count'], 2)
        self.assertTrue(response.json()['can_activate'])

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_toggle_switches_state_and_is_broadcast_ready(self):
        self._seed_ready_room()
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['active'])
        self.assertEqual(response.json()['enabled_by'], self.user.pk)

        state = transcription_service.get_state()
        self.assertTrue(state['active'])
        self.assertTrue(state['asr_configured'])

        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": false}', content_type='application/json')
        self.assertFalse(response.json()['active'])
        self.assertIsNone(transcription_service.get_state()['enabled_by'])

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_toggle_off_remains_allowed_after_quorum_is_lost(self):
        other = self._seed_ready_room()
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertTrue(response.json()['active'])
        room_name = citizens_audio_room_name()
        update_citizens_audio_session(room_name, 'a' * 32, self.user.pk, '1' * 32, False, False)
        update_citizens_audio_session(room_name, 'b' * 32, other.pk, '2' * 32, False, False)

        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": false}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['active'])
        self.assertFalse(response.json()['can_activate'])

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_toggle_stays_off_without_room_quorum(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['active'])
        self.assertFalse(response.json()['room_active'])
        self.assertFalse(response.json()['can_activate'])
        self.assertFalse(transcription_service.get_state()['active'])

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_toggle_stays_off_with_one_ready_participant(self):
        update_citizens_audio_session(citizens_audio_room_name(), 'a' * 32, self.user.pk, '1' * 32, True, False)
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['active'])
        self.assertEqual(response.json()['ready_account_count'], 1)
        self.assertFalse(response.json()['can_activate'])

    @override_settings(ASR_NIM_URL='', ASR_NIM_GRPC_TARGET='', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi', ELEVENLABS_API_KEY='')
    def test_toggle_stays_off_without_asr_configuration(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{"active": true}', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['active'])

    def test_toggle_rejects_invalid_payload(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_toggle'), data='{}', content_type='application/json')
        self.assertEqual(response.status_code, 400)


class TranscriptionSegmentTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='recorder', first_name='Anna')
        self.media_root = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root.name, ASR_KEEP_SEGMENTS=False)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media_root.cleanup)

    def _activate(self):
        with override_settings(ASR_NIM_URL='http://nim:9000'):
            transcription_service.set_active(True, self.user)

    def test_segment_rejected_when_transcription_inactive(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_segment'), data=b'RIFF-fake', content_type='audio/wav')
        self.assertEqual(response.status_code, 409)

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_segment_accepted_in_grace_period_after_disable(self):
        self._activate()
        transcription_service.set_active(False, self.user)
        self.assertFalse(transcription_service.get_state()['active'])
        self.client.force_login(self.user)
        wav = b'RIFF' + b'\x00' * 100
        with patch.object(transcription_service, 'transcribe_audio_file', return_value='trailing'):
            response = self.client.post(f"{reverse('meetings:transcription_segment')}?session_id=s1&seq=1&ts=1700000000", data=wav, content_type='audio/wav')
        self.assertEqual(response.status_code, 200)

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_segment_auto_disables_transcription_after_silence(self):
        self._activate()
        state = cache.get(transcription_service.STATE_CACHE_KEY)
        stale = (timezone.now() - timedelta(seconds=transcription_service.SILENCE_AUTO_DISABLE_SECONDS + 1)).isoformat()
        state['enabled_at'] = stale
        cache.set(transcription_service.STATE_CACHE_KEY, state, transcription_service.STATE_CACHE_TTL)
        self.assertTrue(transcription_service.silence_exceeded())
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_segment'), data=b'RIFF-fake', content_type='audio/wav')
        self.assertEqual(response.status_code, 409)
        self.assertFalse(transcription_service.get_state()['active'])

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_speech_resets_silence_timer(self):
        self._activate()
        self.assertFalse(transcription_service.silence_exceeded())
        state = cache.get(transcription_service.STATE_CACHE_KEY)
        stale = (timezone.now() - timedelta(seconds=transcription_service.SILENCE_AUTO_DISABLE_SECONDS + 1)).isoformat()
        state['enabled_at'] = stale
        cache.set(transcription_service.STATE_CACHE_KEY, state, transcription_service.STATE_CACHE_TTL)
        transcription_service.note_speech()
        self.assertFalse(transcription_service.silence_exceeded())

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_successful_transcription_marks_speech(self):
        self._activate()
        self.client.force_login(self.user)
        with patch.object(transcription_service, 'transcribe_audio_file', return_value='coś'):
            response = self.client.post(f"{reverse('meetings:transcription_segment')}?session_id=s1&seq=0&ts=1700000000", data=b'RIFF' + b'\x00' * 100, content_type='audio/wav')
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(cache.get(transcription_service.LAST_SPEECH_CACHE_KEY))

    @override_settings(ASR_NIM_URL='', ASR_NIM_GRPC_TARGET='', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi', ELEVENLABS_API_KEY='')
    def test_segment_rejected_without_asr_configuration(self):
        cache.set(transcription_service.STATE_CACHE_KEY, {'active': True, 'enabled_by': self.user.pk, 'enabled_at': 'x'})
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_segment'), data=b'RIFF-fake', content_type='audio/wav')
        self.assertEqual(response.status_code, 503)

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_segment_is_transcribed_and_appended_to_daily_document(self):
        self._activate()
        self.client.force_login(self.user)
        wav = b'RIFF' + b'\x00' * 100

        with patch.object(transcription_service, 'transcribe_audio_file', return_value='Dzień dobry') as mock_asr:
            response = self.client.post(f"{reverse('meetings:transcription_segment')}?session_id=s1&seq=0&ts=1700000000", data=wav, content_type='audio/wav')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        mock_asr.assert_called_once()
        post = Post.objects.get(slug__startswith='transkrypcje-')
        self.assertIn(f'{user_display_name(self.user)}: Dzień dobry', post.text)
        self.assertEqual(post.visibility, Post.Visibility.GROUP)
        # audio file is removed after successful transcription
        self.assertFalse(list(Path(self.media_root.name).rglob('*.wav')))

    @override_settings(ASR_NIM_URL='', ASR_NIM_GRPC_TARGET='', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi', ELEVENLABS_API_KEY='')
    def test_transport_prefers_http_then_grpc(self):
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
            tmp.write(b'x')
            tmp_path = Path(tmp.name)
        try:
            with (
                patch.object(transcription_service, '_transcribe_http', return_value='http') as http_mock,
                patch.object(transcription_service, '_transcribe_grpc', return_value='grpc') as grpc_mock,
                patch.object(transcription_service, '_transcribe_elevenlabs', return_value='elevenlabs') as el_mock,
            ):
                with override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_GRPC_TARGET='grpc.example:443', ELEVENLABS_API_KEY=''):
                    self.assertEqual(transcription_service.transcribe_audio_file(tmp_path), 'http')
                with override_settings(ASR_NIM_URL='', ASR_NIM_GRPC_TARGET='grpc.example:443', ELEVENLABS_API_KEY=''):
                    self.assertEqual(transcription_service.transcribe_audio_file(tmp_path), 'grpc')
                with override_settings(ASR_NIM_URL='', ASR_NIM_GRPC_TARGET='', ELEVENLABS_API_KEY=''):
                    self.assertEqual(transcription_service.transcribe_audio_file(tmp_path), 'grpc')
                with override_settings(ASR_NIM_URL='', ASR_NIM_GRPC_TARGET='grpc.example:443', ELEVENLABS_API_KEY='sk-test'):
                    self.assertEqual(transcription_service.transcribe_audio_file(tmp_path), 'elevenlabs')
            http_mock.assert_called()
            self.assertEqual(grpc_mock.call_count, 2)
            el_mock.assert_called_once()
        finally:
            tmp_path.unlink(missing_ok=True)

    @override_settings(ASR_NIM_URL='http://nim:9000', ASR_NIM_API_KEY='', ASR_LANGUAGE='multi')
    def test_segment_rejects_oversized_body(self):
        self._activate()
        self.client.force_login(self.user)
        response = self.client.post(reverse('meetings:transcription_segment'), data=b'x' * (transcription_service.MAX_SEGMENT_BYTES + 2048), content_type='audio/wav')
        self.assertEqual(response.status_code, 400)
