from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from board.models import Post, PostCategory
from board.services import TRANSCRIPT_SLUG_PREFIX, append_transcription_entry

User = get_user_model()


class DailyTranscriptDocumentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='speaker', first_name='Jan', last_name='Kowalski')

    def test_entries_of_one_day_share_a_single_document(self):
        first = append_transcription_entry(speaker_name='Jan', text='Dzień dobry', when=None, actor=self.user)
        second = append_transcription_entry(speaker_name='Anna', text='Witaj', when=None, actor=self.user)

        self.assertEqual(first.pk, second.pk)
        posts = Post.objects.filter(slug__startswith=TRANSCRIPT_SLUG_PREFIX)
        self.assertEqual(posts.count(), 1)
        post = posts.get()
        self.assertEqual(post.visibility, Post.Visibility.GROUP)
        self.assertTrue(post.slug.startswith('transkrypcje-'))
        self.assertIn('[', post.text)
        self.assertIn('Jan: Dzień dobry', post.text)
        self.assertIn('Anna: Witaj', post.text)

    def test_entries_of_different_days_create_separate_documents(self):
        today = timezone.now()
        append_transcription_entry(speaker_name='Jan', text='dziś', when=today, actor=self.user)
        append_transcription_entry(speaker_name='Jan', text='wczoraj', when=today - timedelta(days=1), actor=self.user)

        self.assertEqual(Post.objects.filter(slug__startswith=TRANSCRIPT_SLUG_PREFIX).count(), 2)

    def test_system_category_is_used_when_available(self):
        PostCategory.objects.get_or_create(name=PostCategory.SYSTEM_NAME, defaults={'priority': 900, 'is_protected': True})
        post = append_transcription_entry(speaker_name='Jan', text='tekst', actor=self.user)
        self.assertEqual(post.category_id, PostCategory.get_system_category().pk)
