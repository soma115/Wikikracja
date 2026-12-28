import json
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from meetings.services import topic as topic_service
from meetings.services.topic import TOPIC_CACHE_KEY
from obywatele.services import citizens_audio_user_is_ready, update_citizens_audio_session
from tasks.models import Task

User = get_user_model()

ROOM_NAME = 'citizens-audio-1'


def make_task(**kwargs):
    defaults = {'title': 'Test activity', 'description': 'Description', 'status': Task.Status.ACTIVE, 'phase': Task.Phase.REALIZATION}
    defaults.update(kwargs)
    return Task.objects.create(**defaults)


def join_voice(user, session_id='a' * 32):
    update_citizens_audio_session(ROOM_NAME, session_id, user.pk, 'b' * 32, True, False)


@override_settings(LIVEKIT_INSTANCE_NUMBER='1')
class TopicServiceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='participant', password='pw')

    def test_no_topic_by_default(self):
        self.assertIsNone(topic_service.current_topic())

    def test_set_and_read_topic(self):
        task = make_task()
        payload = topic_service.set_topic(task.pk, self.user)
        self.assertEqual(payload['task_id'], task.pk)
        self.assertEqual(payload['title'], task.title)
        self.assertEqual(payload['version'], 1)
        self.assertTrue(payload['url'].endswith(f'/tasks/{task.pk}/'))
        current = topic_service.current_topic()
        self.assertEqual(current['task_id'], task.pk)
        self.assertEqual(current['version'], 1)

    def test_version_increases_on_every_write(self):
        first = make_task(title='First')
        second = make_task(title='Second')
        topic_service.set_topic(first.pk, self.user)
        payload = topic_service.set_topic(second.pk, self.user)
        self.assertEqual(payload['version'], 2)

    def test_clear_increments_version_and_next_topic_keeps_monotonic_version(self):
        first = make_task(title='First')
        second = make_task(title='Second')
        topic_service.set_topic(first.pk, self.user)

        cleared_version = topic_service.clear_topic(self.user)

        self.assertIsNone(topic_service.current_topic())
        self.assertEqual(cleared_version, 2)
        self.assertEqual(topic_service.initial_state(), {'topic': None, 'version': 2})
        self.assertEqual(topic_service.set_topic(second.pk, self.user)['version'], 3)

    def test_rejects_task_not_in_realization(self):
        proposal = make_task(phase=Task.Phase.PROPOSAL)
        with self.assertRaises(ValueError):
            topic_service.set_topic(proposal.pk, self.user)
        completed = make_task(status=Task.Status.COMPLETED)
        with self.assertRaises(ValueError):
            topic_service.set_topic(completed.pk, self.user)
        self.assertIsNone(topic_service.current_topic())

    def test_stale_topic_is_cleared_on_read(self):
        task = make_task()
        topic_service.set_topic(task.pk, self.user)
        task.phase = Task.Phase.PROPOSAL
        task.save(update_fields=['phase'])
        self.assertIsNone(topic_service.current_topic())
        self.assertEqual(cache.get(TOPIC_CACHE_KEY), {'version': 2})

    def test_participation_requires_ready_session(self):
        self.assertFalse(topic_service.user_can_change_topic(self.user))
        join_voice(self.user)
        self.assertTrue(topic_service.user_can_change_topic(self.user))

    def test_ready_session_expiry_is_respected(self):
        join_voice(self.user)
        sessions = cache.get(f'{ROOM_NAME}:ready-sessions')
        for session in sessions.values():
            session['expires_at'] = time.time() - 1
        cache.set(f'{ROOM_NAME}:ready-sessions', sessions)
        self.assertFalse(citizens_audio_user_is_ready(ROOM_NAME, self.user.pk))

    def test_microphone_state_does_not_matter(self):
        update_citizens_audio_session(ROOM_NAME, 'c' * 32, self.user.pk, 'd' * 32, True, False)
        self.assertTrue(citizens_audio_user_is_ready(ROOM_NAME, self.user.pk))

    def test_initial_state_shape(self):
        task = make_task()
        topic_service.set_topic(task.pk, self.user)
        state = topic_service.initial_state()
        self.assertIn('topic', state)
        self.assertEqual(state['topic']['task_id'], task.pk)

    def test_broadcast_payload(self):
        task = make_task()
        with patch('meetings.services.topic.get_channel_layer') as layer:
            topic_service.set_topic(task.pk, self.user)
        self.assertTrue(layer.called)


@override_settings(LIVEKIT_INSTANCE_NUMBER='1')
class TopicApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='member', password='pw')
        self.client = Client()
        self.client.force_login(self.user)

    def test_get_state_anonymous_redirects(self):
        self.client.logout()
        response = self.client.get(reverse('meetings:topic_state'))
        self.assertEqual(response.status_code, 302)

    def test_get_state_empty(self):
        response = self.client.get(reverse('meetings:topic_state'))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsNone(data['topic'])
        self.assertEqual(data['version'], 0)
        self.assertFalse(data['can_change'])

    def test_set_forbidden_for_non_participant(self):
        task = make_task()
        response = self.client.post(reverse('meetings:topic_set'), data=json.dumps({'task_id': task.pk}), content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_set_success_for_participant(self):
        task = make_task()
        join_voice(self.user)
        response = self.client.post(reverse('meetings:topic_set'), data=json.dumps({'task_id': task.pk}), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['topic']['task_id'], task.pk)
        self.assertEqual(data['version'], data['topic']['version'])
        self.assertTrue(data['can_change'])

    def test_clear_success_for_participant(self):
        task = make_task()
        join_voice(self.user)
        topic_service.set_topic(task.pk, self.user)

        response = self.client.post(reverse('meetings:topic_clear'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'topic': None, 'version': 2, 'can_change': True})
        self.assertIsNone(topic_service.current_topic())

    def test_clear_forbidden_for_non_participant(self):
        response = self.client.post(reverse('meetings:topic_clear'))
        self.assertEqual(response.status_code, 403)

    def test_set_rejects_invalid_payload(self):
        join_voice(self.user)
        response = self.client.post(reverse('meetings:topic_set'), data=json.dumps({'task_id': 'x'}), content_type='application/json')
        self.assertEqual(response.status_code, 400)
        response = self.client.post(reverse('meetings:topic_set'), data='not json', content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_set_rejects_proposal_phase_task(self):
        task = make_task(phase=Task.Phase.PROPOSAL)
        join_voice(self.user)
        response = self.client.post(reverse('meetings:topic_set'), data=json.dumps({'task_id': task.pk}), content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_index_page_renders(self):
        response = self.client.get(reverse('meetings:index'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('data-meetings-page', html)
        self.assertIn('data-transcription-toggle', html)
        self.assertIn('data-citizens-screen-share', html)

    def test_index_lists_realization_candidates_only(self):
        realization = make_task(title='Realization task')
        make_task(title='Proposal task', phase=Task.Phase.PROPOSAL)
        response = self.client.get(reverse('meetings:index'))
        html = response.content.decode()
        self.assertIn('Realization task', html)
        self.assertNotIn('Proposal task', html)
        self.assertIn(f'data-task-id="{realization.pk}"', html)


@override_settings(LIVEKIT_INSTANCE_NUMBER='1', ASR_NIM_URL='http://nim:9000')
class TopicChapterTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='scribe', password='pw')
        # System category required by the document service.
        from board.models import PostCategory

        PostCategory.get_system_category()

    def test_chapter_written_when_transcription_active(self):
        from meetings.services import transcription as transcription_service
        from meetings.services.transcription_analysis import find_transcription_post

        task = make_task()
        transcription_service.set_active(True, self.user)
        topic_service.set_topic(task.pk, self.user)
        post = find_transcription_post()
        self.assertIsNotNone(post)
        self.assertIn('data-transcription-topic="1"', post.text)
        self.assertIn(f'data-task-id="{task.pk}"', post.text)
        self.assertIn(task.title, post.text)

    def test_no_chapter_when_transcription_inactive(self):
        from meetings.services.transcription_analysis import find_transcription_post

        task = make_task()
        topic_service.set_topic(task.pk, self.user)
        self.assertIsNone(find_transcription_post())

    def test_activation_writes_current_topic_chapter(self):
        from meetings.services import transcription as transcription_service
        from meetings.services.transcription_analysis import find_transcription_post

        task = make_task()
        topic_service.set_topic(task.pk, self.user)
        transcription_service.set_active(True, self.user)
        post = find_transcription_post()
        self.assertIsNotNone(post)
        self.assertIn(f'data-task-id="{task.pk}"', post.text)

    def test_direct_repetition_does_not_duplicate(self):
        from meetings.services import transcription as transcription_service
        from meetings.services.transcription_analysis import find_transcription_post

        task = make_task()
        transcription_service.set_active(True, self.user)
        topic_service.set_topic(task.pk, self.user)
        other = make_task(title='Other')
        topic_service.set_topic(other.pk, self.user)
        topic_service.set_topic(task.pk, self.user)
        post = find_transcription_post()
        # task.pk chapter appears twice: first occurrence and the return after 'Other'
        self.assertEqual(post.text.count(f'data-task-id="{task.pk}"'), 2)
        # but 'Other' once, and re-writing the same topic again adds nothing
        topic_service.set_topic(task.pk, self.user)
        post.refresh_from_db()
        self.assertEqual(post.text.count(f'data-task-id="{task.pk}"'), 2)

    def test_chapter_escapes_title(self):
        from meetings.services import transcription as transcription_service
        from meetings.services.transcription_analysis import find_transcription_post

        task = make_task(title='<script>alert(1)</script>')
        transcription_service.set_active(True, self.user)
        topic_service.set_topic(task.pk, self.user)
        post = find_transcription_post()
        self.assertNotIn('<script>', post.text)
        self.assertIn('&lt;script&gt;', post.text)

    def test_parser_preserves_chapter_entries(self):
        from meetings.services import transcription as transcription_service
        from meetings.services.documents import append_transcription_entry
        from meetings.services.transcription_analysis import find_transcription_post, parse_transcript_entries, render_transcript_html, transcript_plain_text

        task = make_task()
        transcription_service.set_active(True, self.user)
        topic_service.set_topic(task.pk, self.user)
        append_transcription_entry(speaker_name='Alice', text='hello world', actor=self.user)
        post = find_transcription_post()
        entries = parse_transcript_entries(transcript_plain_text(post))
        chapters = [entry for entry in entries if entry.chapter_task_id is not None]
        self.assertEqual(len(chapters), 1)
        self.assertEqual(chapters[0].chapter_task_id, task.pk)
        speech = [entry for entry in entries if entry.chapter_task_id is None and entry.speaker]
        self.assertEqual(len(speech), 1)
        rendered = render_transcript_html(entries)
        self.assertIn(f'data-task-id="{task.pk}"', rendered)
        self.assertIn('hello world', rendered)
        # Chapter order is preserved: chapter before speech
        self.assertLess(rendered.index('data-transcription-topic'), rendered.index('hello world'))

    def test_smoothing_preserves_chapters(self):
        from meetings.services.transcription_analysis import TranscriptEntry, smooth_transcript_entries

        entries = [TranscriptEntry('10:00', 'Alice', 'first'), TranscriptEntry(None, None, '[10:05] Temat: X', chapter_task_id=7), TranscriptEntry('10:06', 'Bob', 'second')]
        with patch('meetings.services.transcription_analysis._smooth_chunk_entries', side_effect=lambda chunk, **kwargs: chunk):
            smoothed = smooth_transcript_entries(entries)
        self.assertEqual(len(smoothed), 3)
        self.assertEqual(smoothed[1].chapter_task_id, 7)
        self.assertEqual(smoothed[0].text, 'first')
        self.assertEqual(smoothed[2].text, 'second')
