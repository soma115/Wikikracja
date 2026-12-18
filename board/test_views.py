import re
from unittest.mock import patch
from urllib.parse import urlencode

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from board.models import Post, PostCategory, PostVersion

User = get_user_model()


class BoardDetailNavigationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='board-user', password='pass')
        self.category = PostCategory.objects.create(name='Documents')
        self.other_category = PostCategory.objects.create(name='Other')
        self.client.force_login(self.user)

    def _post(self, title, category=None, visibility=Post.Visibility.PUBLIC, slug=None):
        return Post.objects.create(title=title, text=f'{title} text', author=self.user, category=category, visibility=visibility, slug=slug)

    def test_anonymous_private_document_link_returns_to_document_after_login(self):
        post = self._post('Internal document', visibility=Post.Visibility.GROUP, slug='internal-document')
        recipient = User.objects.create_user(username='mail-recipient', email='recipient@example.com', password='pass', is_active=True)
        EmailAddress.objects.create(user=recipient, email=recipient.email, verified=True, primary=True)
        document_urls = [reverse('board:view_post', kwargs={'pk': post.pk}), reverse('board:view_post_by_slug', kwargs={'slug': post.slug})]
        self.client.logout()

        for document_url in document_urls:
            response = self.client.get(document_url)
            expected_login_url = f"{reverse('account_login')}?{urlencode({'next': document_url})}"

            self.assertRedirects(response, expected_login_url)

        response = self.client.post(reverse('account_login'), {'login': recipient.email, 'password': 'pass', 'next': document_urls[0]})

        self.assertRedirects(response, document_urls[0])
        self.assertContains(self.client.get(document_urls[0]), 'Internal document')

    def test_anonymous_public_document_remains_accessible(self):
        post = self._post('Public document')
        self.client.logout()

        response = self.client.get(reverse('board:view_post', kwargs={'pk': post.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Public document')

    def test_detail_shows_current_document_category(self):
        post = self._post('Categorized document', category=self.category)

        response = self.client.get(reverse('board:view_post', kwargs={'pk': post.pk}))

        self.assertContains(response, '<strong class="tw-detail-meta-value">Documents</strong>', html=True)

    def test_new_visible_document_emits_push_event(self):
        with patch('core.notifications._dispatch_notification') as dispatch:
            with self.captureOnCommitCallbacks(execute=True):
                self._post('New document')

        dispatch.assert_called_once()
        self.assertEqual(dispatch.call_args.kwargs['push_event'], 'document.created')

    def test_post_edit_get_renders_prefilled_form(self):
        post = self._post('Editable')

        response = self.client.get(reverse('board:edit_post', args=[post.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].instance, post)
        self.assertContains(response, 'tw-card')
        self.assertContains(response, 'data-autosave-ignore="1"')

    def test_post_edit_converts_legacy_plaintext_line_breaks_for_tinymce(self):
        post = self._post('Editable')
        post.text = 'A & 1 < 2\nB'
        post.save(update_fields=['text'])

        response = self.client.get(reverse('board:edit_post', args=[post.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].initial['text'], 'A &amp; 1 &lt; 2<br>B')

    def test_post_edit_updates_document(self):
        post = self._post('Editable')
        response = self.client.post(
            reverse('board:edit_post', args=[post.pk]),
            {'title': 'Updated document', 'subtitle': '', 'category': self.category.pk, 'text': 'Updated text', 'visibility': Post.Visibility.PUBLIC, 'is_important': '', 'slug': ''},
        )

        self.assertRedirects(response, reverse('board:view_post', args=[post.pk]))
        post.refresh_from_db()
        self.assertEqual(post.title, 'Updated document')

    def test_post_edit_saves_one_daily_version_only_when_document_changes(self):
        post = self._post('Initial title')
        edit_url = reverse('board:edit_post', args=[post.pk])
        base_data = {'subtitle': '', 'category': '', 'visibility': Post.Visibility.PUBLIC, 'is_important': '', 'slug': ''}

        self.client.post(edit_url, {**base_data, 'title': 'First update', 'text': 'First update text'})
        self.client.post(edit_url, {**base_data, 'title': 'Second update', 'text': 'Second update text'})

        versions = list(post.versions.all())
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0].title, 'Initial title')
        self.assertEqual(versions[0].text, 'Initial title text')
        self.assertEqual(versions[0].updated_by, self.user)

        response = self.client.get(reverse('board:view_post', args=[post.pk]), {'version': versions[0].pk})
        self.assertContains(response, 'Initial title text')
        self.assertContains(response, 'Historia wersji')
        self.assertContains(response, 'Wróć do aktualnego dokumentu')

    def test_unchanged_post_edit_does_not_save_a_version(self):
        post = self._post('Unchanged')

        self.client.post(reverse('board:edit_post', args=[post.pk]), {'title': post.title, 'subtitle': '', 'category': '', 'text': post.text, 'visibility': post.visibility, 'is_important': '', 'slug': ''})

        self.assertFalse(PostVersion.objects.filter(post=post).exists())

    def test_post_version_keeps_previous_attachments(self):
        post = self._post('With attachment')
        attachment = post.attachments.create(file=SimpleUploadedFile('notes.txt', b'old attachment'), filename='notes.txt')

        self.client.post(
            reverse('board:edit_post', args=[post.pk]),
            {'title': 'Updated with attachment', 'subtitle': '', 'category': '', 'text': 'Updated text', 'visibility': post.visibility, 'is_important': '', 'slug': ''},
        )

        version = post.versions.get()
        saved_attachment = version.attachments.get(filename=attachment.filename)
        with saved_attachment.file.open('rb') as saved_file:
            self.assertEqual(saved_file.read(), b'old attachment')

    def test_version_preserves_document_metadata_and_public_history_link(self):
        post = Post.objects.create(title='Internal', text='Internal text', author=self.user, category=self.category, visibility=Post.Visibility.GROUP, is_important=True)
        post.title = 'Public'
        post.text = 'Public text'
        post.visibility = Post.Visibility.PUBLIC
        post.updated_by = self.user
        post.save()
        version = post.versions.get()

        response = self.client.get(reverse('board:view_post', args=[post.pk]), {'version': version.pk})
        self.assertContains(response, 'Documents')
        self.assertContains(response, 'Grupa')
        self.assertContains(response, 'Ważne')

        public_response = self.client.get(reverse('board:public_view_post', args=[post.pk]))
        self.assertContains(public_response, '?versions=1#version-history')

    def test_adding_attachment_saves_previous_document_once(self):
        post = self._post('Attachment change')
        data = {
            'title': post.title,
            'subtitle': '',
            'category': '',
            'text': post.text,
            'visibility': post.visibility,
            'is_important': '',
            'slug': '',
            'attachments': SimpleUploadedFile('new.txt', b'new attachment'),
        }

        self.client.post(reverse('board:edit_post', args=[post.pk]), data)

        version = post.versions.get()
        self.assertFalse(version.attachments.exists())
        self.assertEqual(post.attachments.get().filename, 'new.txt')

    def test_deleting_attachment_saves_the_previous_document(self):
        post = self._post('With attachment')
        attachment = post.attachments.create(file=SimpleUploadedFile('notes.txt', b'old attachment'), filename='notes.txt')

        response = self.client.post(reverse('board:delete_attachment', args=[post.pk, attachment.pk]))

        self.assertRedirects(response, reverse('board:edit_post', args=[post.pk]))
        version = post.versions.get()
        saved_attachment = version.attachments.get()
        self.assertEqual(saved_attachment.filename, 'notes.txt')
        download = self.client.get(reverse('board:serve_version_attachment', args=[saved_attachment.pk]))
        self.assertEqual(b''.join(download.streaming_content), b'old attachment')

    def test_private_document_version_attachments_are_not_public(self):
        post = self._post('Private attachment', visibility=Post.Visibility.GROUP)
        post.attachments.create(file=SimpleUploadedFile('private.txt', b'private contents'), filename='private.txt')
        post.text = 'Updated private document'
        post.updated_by = self.user
        post.save()
        attachment = post.versions.get().attachments.get()
        self.client.logout()

        response = self.client.get(reverse('board:serve_version_attachment', args=[attachment.pk]))

        self.assertEqual(response.status_code, 404)

    def test_deleting_featured_image_saves_its_previous_file(self):
        post = Post(title='With image', text='Image document', author=self.user, visibility=Post.Visibility.PUBLIC)
        post.featured_image = SimpleUploadedFile('cover.jpg', b'old image')
        post.save()

        response = self.client.post(reverse('board:delete_featured_image', args=[post.pk]))

        self.assertRedirects(response, reverse('board:edit_post', args=[post.pk]))
        version = post.versions.get()
        with version.featured_image.open('rb') as saved_image:
            self.assertEqual(saved_image.read(), b'old image')

    def test_post_edit_invalid_title_rerenders_form_without_saving(self):
        post = self._post('Editable')
        response = self.client.post(
            reverse('board:edit_post', args=[post.pk]), {'title': '', 'subtitle': '', 'category': self.category.pk, 'text': 'Updated text', 'visibility': Post.Visibility.PUBLIC, 'is_important': '', 'slug': ''}
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        post.refresh_from_db()
        self.assertEqual(post.title, 'Editable')

    def test_post_edit_visibility_switches_are_exclusive(self):
        post = self._post('Editable')
        response = self.client.post(
            reverse('board:edit_post', args=[post.pk]),
            {'title': 'Editable', 'subtitle': '', 'category': self.category.pk, 'text': 'Updated text', 'visibility': Post.Visibility.GROUP, 'is_important': '', 'slug': ''},
        )

        self.assertRedirects(response, reverse('board:view_post', args=[post.pk]))
        post.refresh_from_db()
        self.assertEqual(post.visibility, Post.Visibility.GROUP)

    def test_featured_image_alt_attribute_is_well_formed(self):
        post = self._post('Featured image title')
        post.featured_image = SimpleUploadedFile('featured.jpg', b'not-an-image', content_type='image/jpeg')
        post.save(update_fields=['featured_image'])

        response = self.client.get(reverse('board:view_post', args=[post.pk]))

        self.assertContains(response, 'alt="Featured image title">')

    def test_detail_navigation_preserves_sort_and_search_context(self):
        first = self._post('Alpha')
        middle = self._post('Bravo')
        last = self._post('Charlie')

        response = self.client.get(reverse('board:view_post', args=[middle.pk]), {'sort': 'title', 'order': 'asc', 'q': 'a'})

        self.assertEqual(response.context['previous_url'], f"{reverse('board:view_post', args=[first.pk])}?sort=title&order=asc&q=a")
        self.assertEqual(response.context['next_url'], f"{reverse('board:view_post', args=[last.pk])}?sort=title&order=asc&q=a")

    def test_detail_navigation_respects_selected_categories(self):
        first = self._post('Alpha', self.category)
        current = self._post('Bravo', self.category)
        self._post('Charlie', self.other_category)

        response = self.client.get(reverse('board:view_post', args=[current.pk]), {'category': self.category.pk})

        self.assertEqual(response.context['previous_url'], reverse('board:view_post', args=[first.pk]) + f'?category={self.category.pk}')
        self.assertIsNone(response.context['next_url'])

    def test_category_filter_renders_only_matching_documents_and_preserves_detail_state(self):
        first = self._post('Alpha', self.category)
        second = self._post('Bravo', self.other_category)
        self._post('Charlie')
        list_url = reverse('board:start')

        response = self.client.get(list_url, {'category': [self.category.pk, self.other_category.pk], 'sort': 'title', 'action': 'unknown'})
        self.assertEqual([post.pk for post in response.context['ordered_posts']], [first.pk, second.pk])
        self.assertContains(response, f'name="category" value="{self.category.pk}" class="tw-form-check-input" checked')
        self.assertContains(response, f'name="category" value="{self.other_category.pk}" class="tw-form-check-input" checked')
        self.assertContains(response, 'name="sort" value="title"')
        self.assertNotContains(response, 'name="action" value="unknown"')
        self.assertContains(response, f'<a href="{reverse("board:view_post", args=[first.pk])}?sort=title&amp;order=asc&amp;category={self.category.pk}&amp;category={self.other_category.pk}"', count=2)
        self.assertNotContains(response, 'Charlie')

        empty_category = PostCategory.objects.create(name='Empty')
        empty = self.client.get(list_url, {'category': empty_category.pk})
        self.assertContains(empty, 'class="tw-empty-state-title"')
        self.assertNotContains(empty, 'Alpha')

    def test_board_stepper_filters_documents(self):
        self._post('Public')
        Post.objects.create(title='Internal', text='Internal text', author=self.user, visibility=Post.Visibility.GROUP)
        Post.objects.create(title='Important', text='Important text', author=self.user, is_important=True)
        deleted = self._post('Deleted')
        deleted.visibility = Post.Visibility.ARCHIVE
        deleted.save(update_fields=['visibility'])

        response = self.client.get(reverse('board:start'), {'tab': 'group'})
        self.assertEqual([post.title for post in response.context['ordered_posts']], ['Important', 'Internal'])
        self.assertEqual(set(response.context['board_tab_counts']), {'group', 'public', 'important', 'archive'})
        self.assertNotIn('mine', response.context['board_tab_counts'])

        internal_titles = {post.title for post in response.context['ordered_posts']}
        self.assertIn('Internal', internal_titles)
        self.assertIn('Important', internal_titles)
        self.assertNotIn('Public', internal_titles)
        self.assertNotIn('Deleted', internal_titles)

    def test_invalid_sort_params_fall_back_to_title_ascending(self):
        response = self.client.get(reverse('board:start'), {'sort': 'invalid', 'order': 'invalid'})

        self.assertEqual(response.context['sort'], 'title')
        self.assertEqual(response.context['order'], 'asc')

    def test_sort_links_preserve_active_stepper_tab(self):
        response = self.client.get(reverse('board:start'), {'tab': 'important'})
        sort_urls = [item['url'] for item in response.context['toolbar_sort_items']]

        self.assertEqual(len(sort_urls), 2)
        self.assertTrue(any('sort=title' in url and 'tab=important' in url for url in sort_urls))
        self.assertTrue(any('sort=date' in url and 'tab=important' in url for url in sort_urls))
        self.assertEqual(response.context['current_tab'], 'important')
        self.assertTrue(response.context['stepper']['steps'][2]['active'])

    def test_active_sort_link_uses_link_appropriate_aria_state(self):
        response = self.client.get(reverse('board:start'), {'sort': 'title', 'order': 'asc'})
        sort_links = re.findall(r'<a\b(?=[^>]*\bdata-sort-state="[^"]*")[^>]*>', response.content.decode())
        active_sort_links = [link for link in sort_links if 'aria-current="true"' in link]

        self.assertEqual(len(sort_links), 2)
        self.assertEqual(len(active_sort_links), 1)
        self.assertTrue(all('aria-pressed=' not in link for link in sort_links))

    def test_archived_document_can_be_opened_without_archive_tab(self):
        post = self._post('Archived')
        post.visibility = Post.Visibility.ARCHIVE
        post.save(update_fields=('visibility',))

        response = self.client.get(reverse('board:view_post', args=[post.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Archived')

    def test_restore_already_active_document_is_idempotent(self):
        post = self._post('Already restored')

        response = self.client.post(reverse('board:restore_post', args=[post.pk]))

        self.assertRedirects(response, reverse('board:view_post', args=[post.pk]))
        post.refresh_from_db()
        self.assertEqual(post.visibility, Post.Visibility.PUBLIC)

    def test_delete_moves_document_to_trash_and_restore_recovers_it(self):
        post = self._post('Movable')

        delete_response = self.client.post(reverse('board:delete_post', args=[post.pk]))
        self.assertRedirects(delete_response, reverse('board:start') + '?tab=archive')
        post.refresh_from_db()
        self.assertEqual(post.visibility, Post.Visibility.ARCHIVE)

        trash_response = self.client.get(reverse('board:start'), {'tab': 'archive'})
        self.assertContains(trash_response, 'Movable')

        restore_response = self.client.post(reverse('board:restore_post', args=[post.pk]))
        self.assertRedirects(restore_response, reverse('board:start') + '?tab=group')
        post.refresh_from_db()
        self.assertEqual(post.visibility, Post.Visibility.GROUP)

    def test_detail_uses_shared_card_and_sanitizes_document_content(self):
        post = self._post('Safe document')
        post.text = '<h2>Visible heading</h2><ul><li>Visible item</li></ul><b>Visible formatting</b><script>alert("unsafe")</script>'
        post.save(update_fields=['text'])

        response = self.client.get(reverse('board:view_post', args=[post.pk]))

        self.assertContains(response, 'tw-card')
        self.assertNotContains(response, 'tw-board-post-card')
        self.assertContains(response, '<h2>Visible heading</h2>', html=True)
        self.assertContains(response, '<ul><li>Visible item</li></ul>', html=True)
        self.assertContains(response, '<b>Visible formatting</b>', html=True)
        self.assertNotContains(response, '<script>alert("unsafe")</script>')
