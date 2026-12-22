from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from board.models import Post, PostCategory
from meetings.services.documents import TRANSCRIPT_SLUG_PREFIX, append_transcription_entry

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
        self.assertIn('<p>[', post.text)
        self.assertIn('</p><p>[', post.text)
        self.assertIn('Jan: Dzień dobry', post.text)
        self.assertIn('Anna: Witaj', post.text)

    def test_entries_are_html_paragraphs_and_escape_html(self):
        append_transcription_entry(speaker_name='<b>Jan</b>', text='<script>alert(1)</script>\nwiersz', actor=self.user)

        post = Post.objects.get(slug__startswith=TRANSCRIPT_SLUG_PREFIX)
        self.assertRegex(post.text, r'<p>\[\d{2}:\d{2}\] &lt;b&gt;Jan&lt;/b&gt;:')
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;<br>wiersz</p>', post.text)
        self.assertNotIn('<script>', post.text)

    def test_legacy_plaintext_document_is_converted_before_append(self):
        day = timezone.localdate()
        slug = f'{TRANSCRIPT_SLUG_PREFIX}{day.isoformat()}'
        post = Post.objects.create(title='legacy', slug=slug, text='[09:00] Jan: A\n[09:01] Anna: B\n', visibility=Post.Visibility.GROUP)

        append_transcription_entry(speaker_name='Jan', text='C', actor=self.user)

        post.refresh_from_db()
        self.assertIn('[09:00] Jan: A<br>[09:01] Anna: B<br><p>[', post.text)

    def test_entries_are_inserted_before_existing_analysis_section(self):
        day = timezone.localdate()
        slug = f'{TRANSCRIPT_SLUG_PREFIX}{day.isoformat()}'
        analysis_section = '<section data-transcription-analysis="1"><h2>Analiza</h2></section>'
        post = Post.objects.create(title='analyzed', slug=slug, text=f'<p>[09:00] Jan: A</p>{analysis_section}', visibility=Post.Visibility.GROUP)

        append_transcription_entry(speaker_name='Anna', text='B', actor=self.user)

        post.refresh_from_db()
        self.assertLess(post.text.index('Anna: B'), post.text.index(analysis_section))
        self.assertEqual(post.text.count(analysis_section), 1)

    def test_entries_of_different_days_create_separate_documents(self):
        today = timezone.now()
        append_transcription_entry(speaker_name='Jan', text='dziś', when=today, actor=self.user)
        append_transcription_entry(speaker_name='Jan', text='wczoraj', when=today - timedelta(days=1), actor=self.user)

        self.assertEqual(Post.objects.filter(slug__startswith=TRANSCRIPT_SLUG_PREFIX).count(), 2)

    def test_system_category_is_used_when_available(self):
        PostCategory.objects.get_or_create(name=PostCategory.SYSTEM_NAME, defaults={'priority': 900, 'is_protected': True})
        post = append_transcription_entry(speaker_name='Jan', text='tekst', actor=self.user)
        self.assertEqual(post.category_id, PostCategory.get_system_category().pk)
