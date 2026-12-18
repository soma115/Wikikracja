"""Testy widoku poczekalnia i liczenia ocen kandydatów."""

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from obywatele.models import Rate, Uzytkownik
from tests.factories import make_locality

User = get_user_model()


class PoczekalniaRatingsTest(TestCase):
    def setUp(self):
        self.citizen_user = User.objects.create_user(username='citizen', email='citizen@example.com', password='secret', is_active=True)
        self.citizen = Uzytkownik.objects.get(uid=self.citizen_user)

        self.candidate1_user = User.objects.create_user(username='cand1', email='cand1@example.com', password='secret', is_active=False)
        self.candidate2_user = User.objects.create_user(username='cand2', email='cand2@example.com', password='secret', is_active=False)
        self.candidate1 = Uzytkownik.objects.get(uid=self.candidate1_user)
        self.candidate2 = Uzytkownik.objects.get(uid=self.candidate2_user)

        self.client.force_login(self.citizen_user)

    def test_opening_waiting_room_does_not_create_rate_records(self):
        """Otwarcie /poczekalnia/ nie powinno tworzyć rekordów Rate."""
        self.client.get(reverse('obywatele:poczekalnia'))

        self.assertEqual(Rate.objects.count(), 0)

    def test_rating_counts_are_individual_per_candidate(self):
        """Głos na jednego kandydata nie powinien zmieniać liczników innych."""
        # Głos pozytywny na kandydata 1
        self.client.post(reverse('obywatele:poczekalnia_szczegoly', kwargs={'pk': self.candidate1_user.pk}), {'action': 'accept'})

        # Głos neutralny na kandydata 2
        self.client.post(reverse('obywatele:poczekalnia_szczegoly', kwargs={'pk': self.candidate2_user.pk}), {'action': 'reset'})

        response = self.client.get(reverse('obywatele:poczekalnia'))

        self.assertEqual(response.status_code, 200)
        candidates = {u.pk: u for u in response.context['uid']}

        # candidate1: 1 positive / 0 neutral / 0 negative
        self.assertEqual(candidates[self.candidate1_user.pk].ratings_positive, 1)
        self.assertEqual(candidates[self.candidate1_user.pk].ratings_neutral, 0)
        self.assertEqual(candidates[self.candidate1_user.pk].ratings_negative, 0)

        # candidate2: 0 positive / 1 neutral / 0 negative
        self.assertEqual(candidates[self.candidate2_user.pk].ratings_positive, 0)
        self.assertEqual(candidates[self.candidate2_user.pk].ratings_neutral, 1)
        self.assertEqual(candidates[self.candidate2_user.pk].ratings_negative, 0)

    def test_neutral_count_only_includes_explicit_neutral_votes(self):
        """Licznik neutralnych ocen liczy tylko explicit kliknięcia 'Indifferent'."""
        # Pozytywny głos
        Rate.objects.create(kandydat=self.candidate1, obywatel=self.citizen, rate=1)
        # Nie tworzymy rekordu rate=0 tylko przez oglądanie — to byłby błąd

        response = self.client.get(reverse('obywatele:poczekalnia'))
        candidates = {u.pk: u for u in response.context['uid']}

        self.assertEqual(candidates[self.candidate1_user.pk].ratings_positive, 1)
        self.assertEqual(candidates[self.candidate1_user.pk].ratings_neutral, 0)
        self.assertEqual(candidates[self.candidate1_user.pk].ratings_negative, 0)


class CandidateDetailVoteHighlightTest(TestCase):
    """Podświetlenie guzików oceny na stronie szczegółów osoby."""

    def setUp(self):
        self.citizen_user = User.objects.create_user(username='detail-citizen', email='detail@example.com', password='secret', is_active=True)
        self.candidate_user = User.objects.create_user(username='detail-candidate', email='dcand@example.com', password='secret', is_active=False)
        self.client.force_login(self.citizen_user)
        self.url = reverse('obywatele:poczekalnia_szczegoly', kwargs={'pk': self.candidate_user.pk})

    def test_unrated_person_shows_hint_animation_without_neutral_highlight(self):
        """Bez kliknięcia żaden guzik nie jest podświetlony, wszystkie mają animację."""
        response = self.client.get(self.url)

        self.assertEqual(response.context['rate'], 'unrated')
        self.assertContains(response, 'tw-btn tw-btn-secondary tw-vote-hint tw-justify-start', count=3)
        self.assertNotContains(response, 'tw-btn tw-btn-primary tw-justify-start')

    def test_explicit_neutral_highlights_neutral_button_without_animation(self):
        """Po kliknięciu 'Indifferent' guzik neutralny jest podświetlony, bez animacji."""
        self.client.post(self.url, {'action': 'reset'})

        response = self.client.get(self.url)

        self.assertEqual(response.context['rate'], 'neutral')
        self.assertContains(response, 'tw-btn tw-btn-primary tw-justify-start" type="submit" name="action" value="reset"')
        self.assertNotContains(response, 'tw-vote-hint')

    def test_accept_highlights_accept_button_without_animation(self):
        """Po kliknięciu 'I accept this person' podświetlony jest guzik akceptacji."""
        self.client.post(self.url, {'action': 'accept'})

        response = self.client.get(self.url)

        self.assertEqual(response.context['rate'], 'positive')
        self.assertContains(response, 'tw-btn tw-btn-primary tw-justify-start" type="submit" name="action" value="accept"')
        self.assertNotContains(response, 'tw-vote-hint')


class CandidateEditRenderTest(TestCase):
    def setUp(self):
        self.citizen_user = User.objects.create_user(username='citizen', email='citizen@example.com', password='secret', is_active=True)
        self.candidate_user = User.objects.create_user(username='candidate', email='candidate@example.com', password='secret', is_active=False)
        self.client.force_login(self.citizen_user)

    def test_candidate_edit_renders(self):
        """Widok edycji profilu kandydata musi renderować szablon bez błędów."""
        response = self.client.get(reverse('obywatele:candidate_edit', kwargs={'pk': self.candidate_user.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'obywatele/candidate_edit.html')

    def test_candidate_edit_requires_login(self):
        client = Client()
        url = reverse('obywatele:candidate_edit', kwargs={'pk': self.candidate_user.pk})

        self.assertEqual(client.get(url).status_code, 302)
        self.assertEqual(client.post(url, {}).status_code, 302)
        self.candidate_user.refresh_from_db()
        self.assertEqual(self.candidate_user.first_name, '')

    def test_candidate_edit_rerenders_invalid_form(self):
        response = self.client.post(reverse('obywatele:candidate_edit', kwargs={'pk': self.candidate_user.pk}), {'first_name': '', 'last_name': '', 'city': ''})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)

    def test_candidate_edit_ignores_unsupported_avatar_upload(self):
        locality = make_locality('PL', 'Warsaw')
        response = self.client.post(
            reverse('obywatele:candidate_edit', kwargs={'pk': self.candidate_user.pk}),
            {
                'first_name': 'Candidate',
                'last_name': 'Profile',
                'country': 'PL',
                'locality': str(locality.pk),
                'locality_text': 'Warsaw',
                'avatar': SimpleUploadedFile('avatar.txt', b'not an image', content_type='text/plain'),
            },
        )

        self.assertEqual(response.status_code, 302)
        self.candidate_user.uzytkownik.refresh_from_db()
        self.assertFalse(self.candidate_user.uzytkownik.avatar)
