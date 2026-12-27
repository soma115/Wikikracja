"""
Testy widoku set_user_language: wybór języka musi działać dla NIEzalogowanych
(strona startowa + cały proces zakładania konta), z trwałością przez cookie
`django_language`, a dla zalogowanych dodatkowo zapisywać się do profilu.
"""

import io
import json
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, call, patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import jwt
from allauth.account.models import EmailAddress, EmailConfirmation, EmailConfirmationHMAC
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.messages import SUCCESS, get_messages
from django.core import mail
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client, RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone as django_timezone
from django.utils.translation import gettext as _
from django.utils.translation import override
from PIL import Image

from ankiety.models import Survey, SurveyOption, SurveyVote
from bookkeeping.models import Partner
from chat.models import Message, MessageReadBy, Room
from glosowania.models import Decyzja, KtoJuzGlosowal, VoteCode
from obywatele.adapter import CustomAccountAdapter
from obywatele.auth_backends import CaseInsensitiveEmailBackend
from obywatele.forms import EmailChangeForm, OnboardingDetailsForm, ProfileForm, UserForm, phone_country_choices
from obywatele.map_data import build_map_payload, get_map_location_records, location_key, normalize_city, normalize_country
from obywatele.map_geocoding import geocode_location, get_cached_coordinates
from obywatele.models import CitizenActivity, Country, DeletionRequest, PrivateNote, Rate, Region, Uzytkownik
from obywatele.services import citizens_audio_room_state_group_name, update_citizens_audio_floor, update_citizens_audio_session
from obywatele.views import _get_citizens_audio_room_service_credentials, _remove_citizens_audio_user_participants, citizens_audio_presence_key, citizens_audio_room_name, is_email_confirmed_for_candidate
from resources.models import Entity
from tasks.models import Task, TaskVote
from tests.factories import DecyzjaFactory, make_locality

PROFILE_POST_DATA = {
    'first_name': 'Jan',
    'last_name': 'Kowalski',
    'phone': '123456789',
    'country': 'PL',
    'street': '',
    'house_number': '',
    'apartment_number': '',
    'job': 'Programista',
    'voivodeship': '',
    'business_active': True,
    'business_website': 'https://example.com',
    'business_description': 'Tworzenie oprogramowania',
}


def profile_post_data(picked=None, **overrides):
    # PROFILE_POST_DATA with a valid catalog locality pick, as the picker posts it.
    picked = picked or make_locality()
    return {**PROFILE_POST_DATA, 'locality': str(picked.pk), 'locality_text': picked.name, **overrides}


class DebugSkipAuthTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='debug-auth', email='debug@example.com', password='correct-password')
        self.backend = CaseInsensitiveEmailBackend()

    @override_settings(DEBUG=False, DEBUG_SKIP_AUTH=True)
    def test_skip_auth_is_ignored_outside_debug_mode(self):
        authenticated = self.backend.authenticate(None, username=self.user.email, password='wrong-password')

        self.assertIsNone(authenticated)

    @override_settings(DEBUG=True, DEBUG_SKIP_AUTH=True)
    def test_skip_auth_still_works_in_debug_mode(self):
        authenticated = self.backend.authenticate(None, username=self.user.email, password='wrong-password')

        self.assertEqual(authenticated, self.user)

    def test_password_login_accepts_different_email_casing(self):
        authenticated = self.backend.authenticate(None, username='DEBUG@EXAMPLE.COM', password='correct-password')

        self.assertEqual(authenticated, self.user)


class LoginByCodePageTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='login-code', email='login-code@example.com', password='secret', is_active=True)
        EmailAddress.objects.create(user=self.user, email=self.user.email, verified=False, primary=True)

    def test_login_page_offers_passwordless_email_code(self):
        response = self.client.get(reverse('account_login'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('account_request_login_code'))
        self.assertContains(response, 'name="password"')

    def test_generated_code_has_six_letters_in_three_character_groups(self):
        code = CustomAccountAdapter().generate_login_code()

        self.assertRegex(code, r"^[BCDFGHJKLMNPQRSTVWXZ]{3}-[BCDFGHJKLMNPQRSTVWXZ]{3}$")

    def test_email_code_logs_user_in_after_confirmation(self):
        request_page = self.client.get(reverse('account_request_login_code'))

        self.assertEqual(request_page.status_code, 200)
        self.assertTemplateUsed(request_page, 'account/request_login_code.html')
        self.assertContains(request_page, 'name="email"')

        with patch.object(CustomAccountAdapter, 'generate_login_code', return_value='HHQ-BRS'):
            response = self.client.post(reverse('account_request_login_code'), {'email': self.user.email})

        self.assertRedirects(response, reverse('account_confirm_login_code'))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('HHQ-BRS', mail.outbox[0].body)

        response = self.client.get(reverse('account_confirm_login_code'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'account/confirm_login_code.html')
        self.assertContains(response, 'name="code"')
        self.assertContains(response, 'autocomplete="one-time-code"')

        response = self.client.post(reverse('account_confirm_login_code'), {'code': 'HHQ-BRS'})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session['_auth_user_id'], str(self.user.pk))
        self.assertTrue(EmailAddress.objects.get(user=self.user, email=self.user.email).verified)

    def test_email_code_accepts_mixed_case_input_and_stores_lowercase(self):
        user = User.objects.create_user(username='mixed-case-code', email='Wojciech.antczak@example.com', password='secret', is_active=True)
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

        with patch.object(CustomAccountAdapter, 'generate_login_code', return_value='HHQ-BRS'):
            response = self.client.post(reverse('account_request_login_code'), {'email': 'WOJCIECH.ANTCZAK@EXAMPLE.COM'})

        self.assertRedirects(response, reverse('account_confirm_login_code'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('HHQ-BRS', mail.outbox[0].body)
        user.refresh_from_db()
        address = EmailAddress.objects.get(user=user)
        self.assertEqual(user.email, 'wojciech.antczak@example.com')
        self.assertEqual(address.email, 'wojciech.antczak@example.com')


class EmailCanonicalizationIntegrationTest(TestCase):
    def test_password_login_accepts_mixed_case_input_after_canonicalizing_storage(self):
        user = User.objects.create_user(username='mixed-case-login', email='Wojciech.antczak@example.com', password='secret', is_active=True)
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

        response = self.client.post(reverse('account_login'), {'login': 'WOJCIECH.ANTCZAK@EXAMPLE.COM', 'password': 'secret'})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/')
        self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))
        user.refresh_from_db()
        address = EmailAddress.objects.get(user=user)
        self.assertEqual(user.email, 'wojciech.antczak@example.com')
        self.assertEqual(address.email, 'wojciech.antczak@example.com')

    def test_unverified_active_user_sees_verification_page_instead_of_onboarding_error(self):
        user = User.objects.create_user(username='unverified-login', email='unverified-login@example.com', password='secret', is_active=True)
        EmailAddress.objects.create(user=user, email=user.email, verified=False, primary=False)

        response = self.client.post(reverse('account_login'), {'login': user.email, 'password': 'secret'}, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Could not find your onboarding account.')
        self.assertEqual(response.redirect_chain, [(reverse('account_email_verification_sent'), 302)])
        self.assertContains(response, reverse('obywatele:resend_email_confirmation'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/accounts/confirm-email/', mail.outbox[0].body)

        response = self.client.post(reverse('obywatele:resend_email_confirmation'), follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.redirect_chain, [(reverse('account_email_verification_sent'), 302)])
        self.assertEqual(len(mail.outbox), 2)

    def test_resend_confirmation_requires_a_pending_login(self):
        response = self.client.post(reverse('obywatele:resend_email_confirmation'))

        self.assertRedirects(response, reverse('account_login'))
        self.assertEqual(len(mail.outbox), 0)

    def test_confirming_email_for_completed_active_user_shows_success_message(self):
        user = User.objects.create_user(username='confirmed-active', email='confirmed-active@example.com', password='secret', is_active=True)
        user.uzytkownik.onboarding_status = Uzytkownik.OnboardingStatus.FORM_COMPLETED
        user.uzytkownik.save(update_fields=['onboarding_status'])
        address = EmailAddress.objects.create(user=user, email=user.email, verified=False, primary=False)
        confirmation = EmailConfirmationHMAC.create(address)

        response = self.client.get(reverse('account_confirm_email', kwargs={'key': confirmation.key}), follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'Potwierdziłeś adres e-mail {user.email}.')
        user.uzytkownik.refresh_from_db()
        self.assertEqual(user.uzytkownik.onboarding_status, Uzytkownik.OnboardingStatus.FORM_COMPLETED)

    def test_password_reset_accepts_mixed_case_input_after_canonicalizing_storage(self):
        user = User.objects.create_user(username='mixed-case-reset', email='Wojciech.antczak@example.com', password='secret', is_active=True)
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

        response = self.client.post(reverse('account_reset_password'), {'email': 'WOJCIECH.ANTCZAK@EXAMPLE.COM'})

        self.assertRedirects(response, reverse('account_reset_password_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/accounts/password/reset/key/', mail.outbox[0].body)
        self.assertNotIn('/accounts/signup/', mail.outbox[0].body)
        user.refresh_from_db()
        address = EmailAddress.objects.get(user=user)
        self.assertEqual(user.email, 'wojciech.antczak@example.com')
        self.assertEqual(address.email, 'wojciech.antczak@example.com')

    def test_invited_user_email_is_stored_lowercase(self):
        form = UserForm(data={'username': 'mixed-case-invite', 'email': 'Wojciech.antczak@example.com', 'first_name': 'Wojciech', 'last_name': 'Antczak'})

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.email, 'wojciech.antczak@example.com')


class EmailCaseNormalizationTest(TestCase):
    def test_user_and_emailaddress_saves_lowercase_email(self):
        user = User.objects.create_user(username='email-normalization', email='New.User@Example.com', password='secret')
        self.assertEqual(user.email, 'new.user@example.com')

        user.email = 'Changed.Address@Example.com'
        user.save()
        user.refresh_from_db()
        self.assertEqual(user.email, 'changed.address@example.com')

        address = EmailAddress.objects.create(user=user, email='Verified.Address@Example.com', verified=True, primary=True)
        self.assertEqual(address.email, 'verified.address@example.com')

        address.email = 'Changed.Verified@Example.com'
        address.save()
        address.refresh_from_db()
        self.assertEqual(address.email, 'changed.verified@example.com')

    def test_email_change_form_persists_new_address_in_lowercase(self):
        user = User.objects.create_user(username='email-change-normalization', email='old@example.com', password='secret')
        form = EmailChangeForm(user, data={'new_email1': 'New.Address@Example.com', 'new_email2': 'NEW.ADDRESS@example.COM', 'password': 'secret'})

        self.assertTrue(form.is_valid(), form.errors)
        request = RequestFactory().post('/change_email/')
        with patch('allauth.account.internal.flows.email_verification.send_verification_email_to_address'):
            address = form.save(request)

        self.assertEqual(address.email, 'new.address@example.com')

    def test_normalize_email_case_command_is_dry_run_by_default(self):
        user = User.objects.create_user(username='email-normalization-dry-run', email='dry.run@example.com', password='secret')
        User.objects.filter(pk=user.pk).update(email='Dry.Run@example.com')
        output = io.StringIO()

        call_command('normalize_email_case', stdout=output)

        user.refresh_from_db()
        self.assertEqual(user.email, 'Dry.Run@example.com')
        self.assertIn('No data changed', output.getvalue())

    def test_normalize_email_case_command_updates_both_email_tables(self):
        user = User.objects.create_user(username='email-normalization-apply', email='apply@example.com', password='secret')
        address = EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        User.objects.filter(pk=user.pk).update(email='Apply@Example.com')
        EmailAddress.objects.filter(pk=address.pk).update(email='Apply@Example.com')

        call_command('normalize_email_case', apply=True, confirm=True, stdout=io.StringIO())

        user.refresh_from_db()
        address.refresh_from_db()
        self.assertEqual(user.email, 'apply@example.com')
        self.assertEqual(address.email, 'apply@example.com')
        self.assertTrue(address.verified)
        self.assertTrue(address.primary)

    def test_normalize_email_case_command_merges_safe_duplicate_email_addresses(self):
        user = User.objects.create_user(username='email-normalization-merge', email='Wojciech.antczak@example.com', password='secret')
        primary = EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        duplicate = EmailAddress.objects.create(user=user, email='pending@example.com', verified=False, primary=False)
        User.objects.filter(pk=user.pk).update(email='Wojciech.antczak@example.com')
        EmailAddress.objects.filter(pk=primary.pk).update(email='Wojciech.antczak@example.com')
        EmailAddress.objects.filter(pk=duplicate.pk).update(email='wojciech.antczak@example.com')

        output = io.StringIO()
        call_command('normalize_email_case', stdout=output)

        self.assertIn('merge 1 duplicate EmailAddress records', output.getvalue())
        self.assertEqual(EmailAddress.objects.filter(user=user).count(), 2)

        call_command('normalize_email_case', apply=True, confirm=True, stdout=io.StringIO())

        user.refresh_from_db()
        addresses = list(EmailAddress.objects.filter(user=user))
        self.assertEqual(user.email, 'wojciech.antczak@example.com')
        self.assertEqual(len(addresses), 1)
        self.assertEqual(addresses[0].pk, primary.pk)
        self.assertEqual(addresses[0].email, 'wojciech.antczak@example.com')
        self.assertTrue(addresses[0].verified)
        self.assertTrue(addresses[0].primary)

    def test_normalize_email_case_command_blocks_duplicate_with_pending_confirmation(self):
        user = User.objects.create_user(username='email-normalization-pending', email='pending@example.com', password='secret')
        primary = EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        duplicate = EmailAddress.objects.create(user=user, email='pending-alias@example.com', verified=False, primary=False)
        EmailAddress.objects.filter(pk=primary.pk).update(email='Pending@Example.com')
        EmailAddress.objects.filter(pk=duplicate.pk).update(email='pending@example.com')
        confirmation = EmailConfirmation.objects.create(email_address=duplicate, key='pending-email-confirmation-key')

        with self.assertRaises(CommandError):
            call_command('normalize_email_case', apply=True, confirm=True, stdout=io.StringIO(), stderr=io.StringIO())

        self.assertTrue(EmailAddress.objects.filter(pk=duplicate.pk).exists())
        self.assertTrue(EmailConfirmation.objects.filter(pk=confirmation.pk).exists())

    def test_normalize_email_case_command_requires_explicit_confirmation(self):
        user = User.objects.create_user(username='email-normalization-confirmation', email='confirm@example.com', password='secret')
        User.objects.filter(pk=user.pk).update(email='Confirm@Example.com')

        with self.assertRaises(CommandError):
            call_command('normalize_email_case', apply=True, stdout=io.StringIO())

        user.refresh_from_db()
        self.assertEqual(user.email, 'Confirm@Example.com')

    def test_normalize_email_case_command_refuses_case_insensitive_duplicates(self):
        first = User.objects.create_user(username='email-normalization-first', email='duplicate@example.com', password='secret')
        second = User.objects.create_user(username='email-normalization-second', email='other@example.com', password='secret')
        User.objects.filter(pk=second.pk).update(email='DUPLICATE@example.com')

        with self.assertRaises(CommandError):
            call_command('normalize_email_case', apply=True, confirm=True, stdout=io.StringIO(), stderr=io.StringIO())

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.email, 'duplicate@example.com')
        self.assertEqual(second.email, 'DUPLICATE@example.com')


class LoginRedirectSafetyTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='redirect-user', email='redirect@example.com', password='secret')
        self.adapter = CustomAccountAdapter()
        self.factory = RequestFactory()

    def test_login_redirect_rejects_external_token_url(self):
        request = self.factory.get('/accounts/login/', {'next': 'https://attacker.example/?token=abc'})
        request.user = self.user

        self.assertEqual(self.adapter.get_login_redirect_url(request), settings.LOGIN_REDIRECT_URL)

    def test_login_redirect_preserves_safe_internal_token_url(self):
        next_url = '/obywatele/onboarding/?token=abc'
        request = self.factory.get('/accounts/login/', {'next': next_url})
        request.user = self.user

        self.assertEqual(self.adapter.get_login_redirect_url(request), next_url)


class SetLanguageAnonymousTest(TestCase):
    """Niezalogowany użytkownik może wybrać język — utrwalony w cookie."""

    def setUp(self):
        self.url = reverse('obywatele:set_language')
        self.cookie_name = settings.LANGUAGE_COOKIE_NAME

    def test_language_endpoint_rejects_get(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)

    def test_anonymous_can_set_language_sets_cookie(self):
        response = self.client.post(self.url, {'language': 'en', 'next': '/'})

        self.assertEqual(response.status_code, 302)
        self.assertIn(self.cookie_name, response.cookies)
        self.assertEqual(response.cookies[self.cookie_name].value, 'en')

    def test_anonymous_invalid_language_ignored(self):
        response = self.client.post(self.url, {'language': 'xx', 'next': '/'})

        self.assertEqual(response.status_code, 302)
        # Nieobsługiwany kod języka w ogóle nie dotyka cookie (gałąź else widoku)
        self.assertNotIn(self.cookie_name, response.cookies)

    def test_external_next_is_rejected(self):
        """Otwarty endpoint nie może być wektorem open-redirect."""
        response = self.client.post(self.url, {'language': 'en', 'next': 'https://evil.example/'})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/')


class SetLanguageAuthenticatedTest(TestCase):
    """Zalogowany użytkownik: wybór zapisuje się do profilu ORAZ do cookie."""

    def setUp(self):
        self.url = reverse('obywatele:set_language')
        self.cookie_name = settings.LANGUAGE_COOKIE_NAME
        self.user = User.objects.create_user(username='lang', password='secret', is_active=True)
        self.client.force_login(self.user)

    def test_authenticated_persists_to_profile_and_cookie(self):
        response = self.client.post(self.url, {'language': 'en', 'next': '/'})

        self.assertEqual(response.status_code, 302)
        self.user.uzytkownik.refresh_from_db()
        self.assertEqual(self.user.uzytkownik.language, 'en')
        self.assertEqual(response.cookies[self.cookie_name].value, 'en')

    def test_authenticated_auto_resets_profile_and_deletes_cookie(self):
        # najpierw ustaw konkretny język
        self.client.post(self.url, {'language': 'en', 'next': '/'})
        # potem "Auto (browser)" = pusty język
        response = self.client.post(self.url, {'language': '', 'next': '/'})

        self.assertEqual(response.status_code, 302)
        self.user.uzytkownik.refresh_from_db()
        self.assertEqual(self.user.uzytkownik.language, '')
        # "Auto" usuwa cookie języka — wygaszenie sygnalizowane przez max-age=0
        self.assertIn(self.cookie_name, response.cookies)
        self.assertEqual(response.cookies[self.cookie_name]['max-age'], 0)


class LanguageSwitcherRenderTest(TestCase):
    """Przełącznik języka jest widoczny przez CAŁY anonimowy flow zakładania konta.

    Wszystkie te strony rozszerzają home/base.html i biegną dla niezalogowanego
    użytkownika, więc dzielą anon-topbar ze switcherem. Asercja na każdym kroku
    pilnuje właściwego wymogu: gdyby ktoś przeniósł switcher poza anon-topbar albo
    dał @login_required na onboarding, te testy to złapią.
    """

    def setUp(self):
        self.switcher_url = reverse('obywatele:set_language')

    def test_home_anonymous_renders_language_switcher(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.switcher_url)

    def test_signup_renders_language_switcher(self):
        response = self.client.get(reverse('account_signup'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.switcher_url)

    def test_onboarding_renders_language_switcher(self):
        # Onboarding biegnie bez @login_required — dostęp z onboarding_user_id w sesji.
        user = User.objects.create_user(username='onb', email='onb@example.com', password='secret', is_active=False)
        session = self.client.session
        session['onboarding_user_id'] = user.id
        session.save()

        response = self.client.get(reverse('obywatele:onboarding_details'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.switcher_url)

    def test_onboarding_saves_profile_location(self):
        user = User.objects.create_user(username='onb-location', email='onb-location@example.com', password='secret', is_active=False)
        session = self.client.session
        session['onboarding_user_id'] = user.id
        session.save()

        response = self.client.post(reverse('obywatele:onboarding_details'), profile_post_data(make_locality('US', 'Boston'), country='US', street='Main Street', house_number='8', apartment_number='2'))

        self.assertRedirects(response, reverse('obywatele:onboarding_waiting'))
        user.uzytkownik.refresh_from_db()
        self.assertEqual(user.uzytkownik.country.code, 'US')
        self.assertEqual(user.uzytkownik.street, 'Main Street')
        self.assertEqual(user.uzytkownik.house_number, '8')
        self.assertEqual(user.uzytkownik.apartment_number, '2')


class OnboardingAccessTest(TestCase):
    def test_active_authenticated_user_can_open_onboarding_without_session_id(self):
        user = User.objects.create_user(username='active-onb', email='active-onb@example.com', password='secret', is_active=True)
        self.client.force_login(user)

        response = self.client.get(reverse('obywatele:onboarding_details'))

        self.assertEqual(response.status_code, 200)


class CitizenMapDataTests(TestCase):
    def test_country_matching_is_exact_and_city_comparison_only_normalizes_whitespace_and_case(self):
        self.assertEqual(normalize_country(' United States '), 'US')
        self.assertEqual(normalize_country('US'), 'US')
        self.assertEqual(normalize_country(' Polska '), 'PL')
        self.assertIsNone(normalize_country('United Stetes'))
        self.assertEqual(normalize_city('  New York '), 'new york')
        self.assertEqual(location_key({'country_code': 'us', 'city': ' New York ', 'street': '', 'house_number': ''}), location_key({'country_code': 'US', 'city': 'new york'}))
        self.assertNotEqual(location_key({'country_code': 'US', 'city': 'Springfield'}), location_key({'country_code': 'PL', 'city': 'Springfield'}))
        self.assertIsNone(location_key({'country_code': '', 'city': 'New York'}))

    def test_location_records_include_only_active_citizens_and_locality_fields(self):
        country = Country.objects.get(code='US')
        boston = make_locality('US', 'Boston')
        citizen = User.objects.create_user(username='map-citizen', first_name='Ada', last_name='Lovelace', is_active=True)
        profile = citizen.uzytkownik
        profile.country = country
        profile.locality = boston
        profile.street = 'Main Street'
        profile.house_number = '14'
        profile.apartment_number = '3'
        profile.phone = '+15555550100'
        profile.save()

        inactive = User.objects.create_user(username='map-candidate', is_active=False)
        inactive.uzytkownik.locality = boston
        inactive.uzytkownik.save(update_fields=['locality'])

        partner = Partner.objects.create(
            name='Map Partner',
            city_legacy='Boston',
            country_legacy=' united states ',
            street='Main Street',
            house_number='14',
            apartment_number='3',
            phone='private-phone',
            email='private@example.com',
            notes='private-notes',
        )
        Partner.objects.create(name='Polish Partner', city_legacy='Kielce', country_legacy='Polska')
        Partner.objects.create(name='Unknown Country Partner', city_legacy='Portland', country_legacy='United Stetes')

        records = get_map_location_records()

        self.assertEqual([record['type'] for record in records].count('citizen'), 1)
        citizen_record = next(record for record in records if record['type'] == 'citizen')
        self.assertEqual(citizen_record['name'], 'Ada Lovelace')
        self.assertEqual(citizen_record['url'], reverse('obywatele:obywatele_szczegoly', args=[citizen.pk]))
        self.assertEqual(citizen_record['location'], {'country_code': 'US', 'city': 'Boston', 'street': 'Main Street', 'house_number': '14'})
        self.assertIn('3', citizen_record['address'])

        partner_record = next(record for record in records if record['type'] == 'partner')
        self.assertEqual(partner_record['location']['country_code'], 'US')
        self.assertEqual(partner_record['location']['street'], 'Main Street')
        self.assertEqual(partner_record['location']['house_number'], '14')
        self.assertEqual(partner_record['url'], reverse('bookkeeping:partner_detail', args=[partner.pk]))
        self.assertEqual(partner_record['address'], 'Main Street 14, 3, Boston, United States')
        self.assertNotIn('apartment_number', partner_record['location'])
        polish_partner_record = next(record for record in records if record['name'] == 'Polish Partner')
        self.assertEqual(polish_partner_record['location']['country_code'], 'PL')
        self.assertEqual(polish_partner_record['location']['city'], 'Kielce')
        self.assertEqual({record['type'] for record in records}, {'citizen', 'partner'})
        for record in records:
            self.assertNotIn('email', record)
            self.assertNotIn('phone', record)
            self.assertNotIn('notes', record)

        unknown_partner = next(record for record in records if record['name'] == 'Unknown Country Partner')
        self.assertIsNone(location_key(unknown_partner['location']))
        self.assertEqual(partner.name, 'Map Partner')
        self.assertFalse(inactive.is_active)

    def test_map_includes_only_public_active_resources_with_own_city(self):
        author = User.objects.create_user(username='entity-map-author', is_active=True)
        country = Country.objects.get(code='US')
        boston = make_locality('US', 'Boston')
        new_york = make_locality('US', 'New York')
        author.uzytkownik.country = country
        author.uzytkownik.locality = boston
        author.uzytkownik.save(update_fields=['country', 'locality'])
        Entity.objects.create(entity_type=Entity.Type.FINANCIAL_ASSET, name='Financial unit not mapped', code='MAP', symbol='M', is_currency=True)
        offer = Entity.objects.create(
            entity_type=Entity.Type.RESOURCE,
            resource_kind=Entity.ResourceKind.GIVE,
            name='Community drill',
            author=author,
            is_community_owned=True,
            country=country,
            locality=boston,
            street='Private Road',
            house_number='12',
            apartment_number='3',
        )
        need = Entity.objects.create(
            entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.NEED, name='Bike needed', author=author, assigned_member=author.uzytkownik, country=country, locality=new_york
        )
        Entity.objects.create(
            entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Closed offer', author=author, is_community_owned=True, country=country, locality=boston, is_closed=True
        )
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='No own location', author=author, assigned_member=author.uzytkownik)
        inactive = User.objects.create_user(username='entity-map-inactive', is_active=False)
        Entity.objects.create(
            entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Inactive owner', author=author, assigned_member=inactive.uzytkownik, country=country, locality=boston
        )

        records = get_map_location_records()
        resources = [record for record in records if record['type'] == 'resource']
        self.assertEqual({record['name'] for record in resources}, {offer.name, need.name})
        offer_record = next(record for record in resources if record['name'] == offer.name)
        self.assertEqual(offer_record['location'], {'country_code': 'US', 'city': 'Boston', 'street': 'Private Road', 'house_number': '12'})
        self.assertEqual(offer_record['address'], 'Private Road 12, Boston, United States')
        self.assertIn('q=Community+drill', next(record for record in resources if record['name'] == offer.name)['url'])

    def test_map_payload_deduplicates_guest_points_and_groups_member_markers_by_kind(self):
        records = [
            {'type': 'citizen', 'name': 'One', 'address': 'Private address', 'url': '/citizen/1/', 'location': {'country_code': 'PL', 'city': 'Warsaw'}},
            {'type': 'citizen', 'name': 'Two', 'address': 'Another private address', 'url': '/citizen/2/', 'location': {'country_code': 'pl', 'city': ' warsaw '}},
            {'type': 'partner', 'name': 'Partner', 'address': 'Partner address', 'url': '/partner/1/', 'location': {'country_code': 'PL', 'city': 'Warsaw'}},
            {'type': 'resource', 'name': 'Offer', 'address': 'Offer address', 'url': '/resource/1/', 'location': {'country_code': 'PL', 'city': 'Krakow'}},
            {'type': 'partner', 'name': 'Unmapped', 'address': 'Unknown country', 'url': '/partner/2/', 'location': {'country_code': '', 'city': 'Nowhere'}},
        ]
        calls = []

        def geocode(location):
            calls.append(location.copy())
            return {'warsaw': (52.23, 21.01), 'krakow': (50.06, 19.94)}.get(location['city'].strip().casefold())

        guest_payload = build_map_payload(records, geocode, show_details=False)
        self.assertEqual(guest_payload, {'points': [{'lat': 50.06, 'lon': 19.94}, {'lat': 52.23, 'lon': 21.01}]})
        self.assertEqual(len(calls), 2)
        self.assertEqual(set(guest_payload['points'][0]), {'lat', 'lon'})
        self.assertNotIn('unmapped', guest_payload)

        calls.clear()
        member_payload = build_map_payload(records, geocode, show_details=True)
        citizens = [marker for marker in member_payload['markers'] if marker['type'] == 'citizen']
        partners = [marker for marker in member_payload['markers'] if marker['type'] == 'partner']
        self.assertEqual(len(citizens), 1)
        self.assertEqual(len(citizens[0]['items']), 2)
        self.assertEqual(len(partners), 1)
        self.assertEqual([marker['type'] for marker in member_payload['markers']].count('resource'), 1)
        self.assertEqual([item['name'] for item in member_payload['unmapped']], ['Unmapped'])
        self.assertEqual(len(calls), 2)


class CommunityMapViewTests(TestCase):
    def setUp(self):
        self.map_url = reverse('obywatele:mapa')
        self.data_url = reverse('obywatele:mapa_data')
        self.records = [
            {
                'type': 'citizen',
                'name': 'Map Citizen',
                'address': 'Main Street 4, Warsaw, Poland',
                'url': '/obywatele/1/',
                'location': {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Main Street', 'house_number': '4'},
            },
            {
                'type': 'partner',
                'name': 'Map Partner',
                'address': 'Main Street 4, Warsaw, Poland',
                'url': '/bookkeeping/partner/1/',
                'location': {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Main Street', 'house_number': '4'},
            },
        ]

    def test_guest_is_redirected_from_map_page(self):
        response = self.client.get(self.map_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(parse_qs(urlsplit(response.url).query)['next'], [self.map_url])

    def test_guest_is_redirected_from_map_data_endpoint(self):
        with patch('obywatele.views.citizens.get_map_location_records') as get_records:
            response = self.client.get(self.data_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(parse_qs(urlsplit(response.url).query)['next'], [self.data_url])
        get_records.assert_not_called()

    def test_inactive_user_is_redirected_from_map_and_data_endpoint(self):
        inactive = User.objects.create_user(username='map-inactive-user', is_active=False)
        self.client.force_login(inactive)

        for url in (self.map_url, self.data_url):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(parse_qs(urlsplit(response.url).query), {'next': [url]})

    @override_settings(MAP_GEOCODING_ENABLED=True)
    def test_resource_exact_location_is_geocoded_for_members(self):
        member = User.objects.create_user(username='map-resource-member', is_active=True)
        country = Country.objects.get(code='US')
        Entity.objects.create(
            entity_type=Entity.Type.RESOURCE,
            resource_kind=Entity.ResourceKind.GIVE,
            name='Shared drill',
            author=member,
            is_community_owned=True,
            country=country,
            locality=make_locality('US', 'Boston'),
            street='Private Road',
            house_number='12',
            apartment_number='3',
        )
        self.client.force_login(member)

        with patch('obywatele.views.citizens.geocode_location', return_value=(42.36, -71.06)) as geocode_location:
            member_data = self.client.get(self.data_url).json()

        geocode_location.assert_called_once_with({'country_code': 'US', 'city': 'Boston', 'street': 'Private Road', 'house_number': '12'})
        self.assertEqual([marker['type'] for marker in member_data['markers']], ['resource'])
        self.assertEqual(member_data['markers'][0]['items'][0]['name'], 'Shared drill')
        self.assertEqual(member_data['markers'][0]['items'][0]['address'], 'Private Road 12, Boston, United States')

    @override_settings(MAP_GEOCODING_ENABLED=True)
    def test_resource_city_only_location_is_geocoded_for_members(self):
        member = User.objects.create_user(username='map-city-resource-member', is_active=True)
        country = Country.objects.get(code='PL')
        Entity.objects.create(
            entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Water container', author=member, is_community_owned=True, country=country, locality=make_locality('PL', 'Łódź')
        )
        self.client.force_login(member)

        with patch('obywatele.views.citizens.geocode_location', return_value=(51.77, 19.46)) as geocode_location:
            member_data = self.client.get(self.data_url).json()

        geocode_location.assert_called_once_with({'country_code': 'PL', 'city': 'Łódź', 'street': '', 'house_number': ''})
        self.assertEqual([marker['type'] for marker in member_data['markers']], ['resource'])
        self.assertEqual(member_data['markers'][0]['items'][0]['name'], 'Water container')
        self.assertEqual(member_data['markers'][0]['items'][0]['address'], 'Łódź, Poland')

    @override_settings(MAP_GEOCODING_ENABLED=True)
    def test_active_member_page_uses_the_citizen_stepper_and_details_payload(self):
        member = User.objects.create_user(username='map-member', is_active=True)
        self.client.force_login(member)

        page = self.client.get(self.map_url)
        with patch('obywatele.views.citizens.get_map_location_records', return_value=self.records), patch('obywatele.views.citizens.geocode_location', return_value=(52.2, 21.0)):
            response = self.client.get(self.data_url)

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'tw-stepper-nav')
        self.assertContains(page, reverse('obywatele:mapa'))
        self.assertContains(page, 'fa-map-marker-alt')
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual({marker['type'] for marker in payload['markers']}, {'citizen', 'partner'})
        self.assertEqual(payload['unmapped'], [])
        self.assertNotIn('email', response.content.decode())
        self.assertNotIn('phone', response.content.decode())

    @override_settings(MAP_GEOCODING_ENABLED=True)
    def test_map_data_includes_coordinates_from_the_active_users_profile_marker(self):
        member = User.objects.create_user(username='map-origin-member', is_active=True)
        self.client.force_login(member)
        own_profile_url = reverse('obywatele:obywatele_szczegoly', args=[member.pk])
        records = [
            {
                'type': 'citizen',
                'name': 'Map origin',
                'address': 'Own Street 12, Warsaw',
                'url': own_profile_url,
                'location': {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Own Street', 'house_number': '12'},
            },
            {
                'type': 'partner',
                'name': 'Map destination',
                'address': 'Other Street 4, Warsaw',
                'url': '/bookkeeping/partner/1/',
                'location': {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Other Street', 'house_number': '4'},
            },
        ]

        with patch('obywatele.views.citizens.get_map_location_records', return_value=records), patch('obywatele.views.citizens.geocode_location', side_effect=[(52.0, 20.0), (52.1, 20.1)]):
            response = self.client.get(self.data_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['origin'], {'lat': 52.0, 'lon': 20.0})

    @override_settings(MAP_GEOCODING_ENABLED=False)
    def test_geocoding_stays_disabled_until_explicitly_configured(self):
        member = User.objects.create_user(username='map-cache-only-member', is_active=True)
        self.client.force_login(member)

        with (
            patch('obywatele.views.citizens.get_map_location_records', return_value=self.records),
            patch('obywatele.views.citizens.get_cached_coordinates', return_value=None),
            patch('obywatele.views.citizens.geocode_location', side_effect=AssertionError('external geocoding must be disabled')),
        ):
            response = self.client.get(self.data_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()['unmapped']), 2)


class MapGeocodingTests(TestCase):
    def response(self, payload):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(payload).encode('utf-8')
        return response

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_precise_address_uses_only_location_fields_and_is_cached(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Main Street', 'house_number': '14', 'apartment_number': '3'}
        result = [{'lat': '52.1', 'lon': '21.1', 'name': 'Warsaw', 'address': {'country_code': 'pl', 'city': 'Warsaw', 'road': 'Main Street', 'house_number': '14'}}]
        response = self.response(result)

        with patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True), patch('obywatele.map_geocoding.urlopen', return_value=response) as open_url:
            self.assertEqual(geocode_location(location), (52.1, 21.1))
            self.assertEqual(geocode_location(location), (52.1, 21.1))

        self.assertEqual(open_url.call_count, 1)
        request = open_url.call_args.args[0]
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(query['countrycodes'], ['pl'])
        self.assertEqual(query['city'], ['Warsaw'])
        self.assertEqual(query['street'], ['14 Main Street'])
        self.assertNotIn('apartment_number', query)
        self.assertNotIn('name', query)
        self.assertEqual(request.get_header('User-agent'), 'Wikikracja test/1.0')

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_precise_address_matches_street_prefix_and_diacritic_variants(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Gdynia', 'street': 'ul. Świętojańska', 'house_number': '12'}
        result = [{'lat': '54.52', 'lon': '18.54', 'address': {'country_code': 'pl', 'city': 'Gdynia', 'road': 'Swietojanska', 'house_number': '12'}}]

        with patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True), patch('obywatele.map_geocoding.urlopen', return_value=self.response(result)) as open_url:
            self.assertEqual(geocode_location(location), (54.52, 18.54))

        self.assertEqual(open_url.call_count, 1)

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_unconfirmed_address_falls_back_to_exact_city_result(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Unknown Road', 'house_number': '999'}
        wrong_address = [{'lat': '52.1', 'lon': '21.1', 'name': 'Warsaw', 'address': {'country_code': 'pl', 'city': 'Warsaw', 'road': 'Other Road', 'house_number': '1'}}]
        city_match = [{'lat': '52.2', 'lon': '21.2', 'name': 'Warsaw', 'address': {'country_code': 'pl', 'city': 'Warsaw'}}]

        with (
            patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True),
            patch('obywatele.map_geocoding.urlopen', side_effect=[self.response(wrong_address), self.response([]), self.response(city_match)]) as open_url,
        ):
            self.assertEqual(geocode_location(location), (52.2, 21.2))

        self.assertEqual(open_url.call_count, 3)
        street_query = parse_qs(urlsplit(open_url.call_args_list[1].args[0].full_url).query)
        self.assertEqual(street_query['street'], ['Unknown Road'])
        city_query = parse_qs(urlsplit(open_url.call_args_list[2].args[0].full_url).query)
        self.assertNotIn('street', city_query)
        self.assertEqual(city_query['limit'], ['5'])

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_unconfirmed_address_falls_back_to_matching_street_before_city(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Main Street', 'house_number': '999'}
        exact_match_elsewhere = [{'lat': '54.1', 'lon': '19.1', 'name': '999 Main Street', 'address': {'country_code': 'pl', 'village': 'Other Village', 'road': 'Main Street', 'house_number': '999'}}]
        street_match = [{'lat': '52.15', 'lon': '21.15', 'name': 'Main Street', 'address': {'country_code': 'pl', 'city': 'Warsaw', 'road': 'Main Street'}}]
        city_match = [{'lat': '52.2', 'lon': '21.2', 'name': 'Warsaw', 'address': {'country_code': 'pl', 'city': 'Warsaw'}}]

        def geocoder_response(request, timeout):
            query = parse_qs(urlsplit(request.full_url).query)
            if query.get('street') == ['Main Street']:
                return self.response(street_match)
            if query.get('street') == ['999 Main Street']:
                return self.response(exact_match_elsewhere)
            return self.response(city_match)

        with patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True), patch('obywatele.map_geocoding.urlopen', side_effect=geocoder_response) as open_url:
            self.assertEqual(geocode_location(location), (52.15, 21.15))

        self.assertEqual(get_cached_coordinates(location), (52.15, 21.15))
        self.assertEqual(open_url.call_count, 2)
        street_query = parse_qs(urlsplit(open_url.call_args_list[1].args[0].full_url).query)
        self.assertEqual(street_query['street'], ['Main Street'])
        self.assertEqual(street_query['city'], ['Warsaw'])

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_city_only_location_uses_city_center_without_a_street_address(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Kielce'}
        city_center = [
            {'lat': '50.87', 'lon': '20.63', 'name': 'Kielce', 'class': 'place', 'type': 'city', 'address': {'country_code': 'pl', 'city': 'Kielce'}},
            {'lat': '50.88', 'lon': '20.64', 'name': 'Cafe', 'class': 'amenity', 'type': 'cafe', 'address': {'country_code': 'pl', 'city': 'Kielce'}},
        ]

        with patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True), patch('obywatele.map_geocoding.urlopen', return_value=self.response(city_center)) as open_url:
            self.assertEqual(geocode_location(location), (50.87, 20.63))

        query = parse_qs(urlsplit(open_url.call_args.args[0].full_url).query)
        self.assertEqual(query['city'], ['Kielce'])
        self.assertEqual(query['countrycodes'], ['pl'])
        self.assertEqual(query['limit'], ['5'])
        self.assertNotIn('street', query)

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_changed_house_number_uses_a_new_cache_key(self):
        cache.clear()
        first_location = {'country_code': 'PL', 'city': 'Warsaw', 'street': 'Main Street', 'house_number': '14'}
        second_location = {**first_location, 'house_number': '15'}
        first_result = [{'lat': '52.1', 'lon': '21.1', 'address': {'country_code': 'pl', 'city': 'Warsaw', 'road': 'Main Street', 'house_number': '14'}}]
        second_result = [{'lat': '52.2', 'lon': '21.2', 'address': {'country_code': 'pl', 'city': 'Warsaw', 'road': 'Main Street', 'house_number': '15'}}]

        with (
            patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True),
            patch('obywatele.map_geocoding.urlopen', side_effect=[self.response(first_result), self.response(second_result)]) as open_url,
        ):
            self.assertEqual(geocode_location(first_location), (52.1, 21.1))
            self.assertEqual(geocode_location(second_location), (52.2, 21.2))

        self.assertEqual(open_url.call_count, 2)

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_ambiguous_city_results_fall_back_to_the_top_geocoder_hit(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Springfield'}
        ambiguous = [
            {'lat': '52.1', 'lon': '21.1', 'name': 'Springfield', 'address': {'country_code': 'pl', 'city': 'Springfield'}},
            {'lat': '52.2', 'lon': '21.2', 'name': 'Springfield', 'address': {'country_code': 'pl', 'city': 'Springfield'}},
        ]

        with (
            patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True),
            patch('obywatele.map_geocoding.urlopen', return_value=self.response(ambiguous)) as open_url,
            patch('obywatele.map_geocoding.cache.set', wraps=cache.set) as cache_set,
        ):
            self.assertEqual(geocode_location(location), (52.1, 21.1))

        self.assertEqual(open_url.call_count, 1)
        self.assertTrue(any(call.args[1] == (52.1, 21.1) and call.args[2] == 30 * 24 * 60 * 60 for call in cache_set.call_args_list))

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_city_match_accepts_containing_administrative_name(self):
        cache.clear()
        location = {'country_code': 'GB', 'city': 'London'}
        greater_london = [
            {
                'lat': '51.5074456',
                'lon': '-0.1277653',
                'name': 'Greater London',
                'class': 'boundary',
                'type': 'administrative',
                'address': {'country_code': 'gb', 'city': 'Greater London', 'country': 'United Kingdom'},
            }
        ]

        with patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True), patch('obywatele.map_geocoding.urlopen', return_value=self.response(greater_london)):
            self.assertEqual(geocode_location(location), (51.5074456, -0.1277653))

    @override_settings(MAP_GEOCODER_URL='https://nominatim.example/search', MAP_GEOCODER_USER_AGENT='Wikikracja test/1.0')
    def test_network_error_is_cached_briefly_without_repeating_the_request(self):
        cache.clear()
        location = {'country_code': 'PL', 'city': 'Nowhere'}

        with (
            patch('obywatele.map_geocoding._wait_for_nominatim_slot', return_value=True),
            patch('obywatele.map_geocoding.urlopen', side_effect=URLError('offline')) as open_url,
            patch('obywatele.map_geocoding.cache.set', wraps=cache.set) as cache_set,
        ):
            self.assertIsNone(geocode_location(location))
            self.assertIsNone(geocode_location(location))

        self.assertEqual(open_url.call_count, 1)
        self.assertTrue(any(call.args[1] is None and call.args[2] == 15 * 60 for call in cache_set.call_args_list))


@override_settings(LIVEKIT_INSTANCE_NUMBER='1', LIVEKIT_API_URL='')
class CitizenAudioTokenViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='voice-member', password='secret', is_active=True)
        self.client.force_login(self.user)
        self.url = reverse('obywatele:citizens_audio_token')
        self.preference_url = reverse('obywatele:citizens_audio_preference')
        self.leave_url = reverse('obywatele:citizens_audio_leave_all')
        self.presence_url = reverse('obywatele:citizens_audio_presence')
        self.session_url = reverse('obywatele:citizens_audio_session')
        self.floor_url = reverse('obywatele:citizens_audio_floor')
        cache.delete('citizens-audio-1:ready-sessions')
        cache.delete('citizens-audio-1:ready-sessions:aggregate')
        cache.delete('citizens-audio-1:ready-sessions:lock')
        cache.delete(f'citizens-audio-1:audio-ownership:{self.user.pk}')
        cache.delete('citizens-audio-1:floor')
        cache.delete('citizens-audio-1:floor:lock')

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes')
    def test_active_member_gets_short_lived_audio_only_room_token(self):
        other_user = User.objects.create_user(username='voice-ready-other', password='secret', is_active=True)
        session_id = 'a' * 32
        own_key = citizens_audio_presence_key(self.user.pk)
        update_citizens_audio_session('citizens-audio-1', session_id, self.user.pk, own_key, True, True)
        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), True, False)
        update_citizens_audio_floor('citizens-audio-1', session_id, self.user.pk, own_key, True)
        response = self.client.get(self.url, {'session_id': session_id})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['is_owner'])
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response.json()['url'], 'wss://voice.example.test')
        self.assertTrue(response.json()['muted'])
        self.assertFalse(response.json()['preference_configured'])
        self.assertEqual(response.json()['capture_options'], settings.CITIZENS_AUDIO_CAPTURE_OPTIONS)
        self.assertEqual(response.json()['floor']['speaker_key'], own_key)
        self.assertGreater(response.json()['floor']['expires_in_ms'], 0)
        claims = jwt.decode(response.json()['token'], 'test-secret-key-for-voice-chat-jwt-32-bytes', algorithms=['HS256'])
        presence_key = response.json()['presence_key']
        self.assertEqual(claims['iss'], 'test-key')
        self.assertEqual(claims['video']['room'], 'citizens-audio-1')
        self.assertTrue(claims['video']['roomJoin'])
        self.assertTrue(claims['video']['canSubscribe'])
        self.assertEqual(claims['video']['canPublishSources'], ['microphone', 'screen_share', 'screen_share_audio'])
        self.assertFalse(claims['video']['canPublishData'])
        self.assertEqual(claims['name'], 'voice-member')
        self.assertRegex(presence_key, r'^[a-f0-9]{32}$')
        self.assertRegex(claims['sub'], rf'^citizens-audio-{presence_key}-[A-Za-z0-9]+$')
        self.assertLessEqual(claims['exp'] - claims['iat'], 10 * 60)

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes')
    def test_token_uses_saved_unmuted_preference(self):
        profile = self.user.uzytkownik
        profile.citizens_audio_muted = False
        profile.save(update_fields=['citizens_audio_muted'])
        other_user = User.objects.create_user(username='voice-ready-other', password='secret', is_active=True)
        session_id = 'a' * 32
        update_citizens_audio_session('citizens-audio-1', session_id, self.user.pk, citizens_audio_presence_key(self.user.pk), True, False)
        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), True, True)

        response = self.client.get(self.url, {'session_id': session_id})

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['muted'])
        self.assertTrue(response.json()['preference_configured'])

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes')
    def test_second_session_of_same_user_stays_passive_without_microphone_grant(self):
        other_user = User.objects.create_user(username='voice-ready-other', password='secret', is_active=True)
        first_session = 'a' * 32
        second_session = 'c' * 32
        own_key = citizens_audio_presence_key(self.user.pk)
        update_citizens_audio_session('citizens-audio-1', first_session, self.user.pk, own_key, True, True)
        update_citizens_audio_session('citizens-audio-1', second_session, self.user.pk, own_key, True, True)
        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), True, False)

        first = self.client.get(self.url, {'session_id': first_session})
        second = self.client.get(self.url, {'session_id': second_session})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(first.json()['is_owner'])
        self.assertFalse(second.json()['is_owner'])
        first_claims = jwt.decode(first.json()['token'], 'test-secret-key-for-voice-chat-jwt-32-bytes', algorithms=['HS256'])
        second_claims = jwt.decode(second.json()['token'], 'test-secret-key-for-voice-chat-jwt-32-bytes', algorithms=['HS256'])
        self.assertIn('microphone', first_claims['video']['canPublishSources'])
        self.assertNotIn('microphone', second_claims['video']['canPublishSources'])
        self.assertIn('screen_share', second_claims['video']['canPublishSources'])

    def test_session_heartbeat_claims_renews_and_reports_ownership(self):
        owner_payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        passive_payload = {'session_id': 'c' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}

        owner = self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        passive = self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')
        renewed = self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        still_passive = self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')

        self.assertTrue(owner.json()['is_owner'])
        self.assertFalse(passive.json()['is_owner'])
        self.assertTrue(renewed.json()['is_owner'])
        self.assertFalse(still_passive.json()['is_owner'])

    def test_passive_session_claims_ownership_after_the_owner_lease_expires(self):
        owner_payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        passive_payload = {'session_id': 'c' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')

        cache.delete(f'citizens-audio-1:audio-ownership:{self.user.pk}')

        takeover = self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')
        former_owner = self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        self.assertTrue(takeover.json()['is_owner'])
        self.assertFalse(former_owner.json()['is_owner'])

    def test_not_ready_session_heartbeat_does_not_claim_ownership(self):
        payload = {'session_id': 'a' * 32, 'ready': False, 'microphone_enabled': False, 'disconnect_generation': 0}

        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['is_owner'])
        self.assertIsNone(cache.get(f'citizens-audio-1:audio-ownership:{self.user.pk}'))

    def test_leave_all_releases_the_ownership_lease(self):
        owner_payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        response = self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        self.assertTrue(response.json()['is_owner'])

        with patch('obywatele.views.audio._broadcast_citizens_audio_disconnect'), patch('obywatele.views.audio._remove_citizens_audio_user_participants'):
            leave = self.client.post(self.leave_url)

        self.assertEqual(leave.status_code, 200)
        self.assertIsNone(cache.get(f'citizens-audio-1:audio-ownership:{self.user.pk}'))

    def test_handoff_heartbeat_releases_ownership_for_the_restored_successor(self):
        owner_payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        passive_payload = {'session_id': 'c' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')

        handoff = self.client.post(self.session_url, json.dumps({**owner_payload, 'handoff': True}), content_type='application/json')

        self.assertEqual(handoff.status_code, 200)
        self.assertFalse(handoff.json()['is_owner'])
        self.assertIsNone(cache.get(f'citizens-audio-1:audio-ownership:{self.user.pk}'))

        successor_payload = {'session_id': 'd' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        successor = self.client.post(self.session_url, json.dumps(successor_payload), content_type='application/json')
        passive_after_transfer = self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')

        self.assertTrue(successor.json()['is_owner'])
        self.assertFalse(passive_after_transfer.json()['is_owner'])

    def test_handoff_heartbeat_does_not_renew_the_ownership_lease(self):
        owner_payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')

        with patch('obywatele.views.audio._claim_audio_ownership') as claim:
            self.client.post(self.session_url, json.dumps({**owner_payload, 'handoff': True}), content_type='application/json')

        claim.assert_not_called()

    def test_handoff_heartbeat_of_passive_session_keeps_the_owner_lease(self):
        owner_payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        passive_payload = {'session_id': 'c' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        self.client.post(self.session_url, json.dumps(passive_payload), content_type='application/json')

        self.client.post(self.session_url, json.dumps({**passive_payload, 'handoff': True}), content_type='application/json')

        self.assertEqual(cache.get(f'citizens-audio-1:audio-ownership:{self.user.pk}'), 'a' * 32)
        renewed_owner = self.client.post(self.session_url, json.dumps(owner_payload), content_type='application/json')
        third_session = self.client.post(self.session_url, json.dumps({**passive_payload, 'session_id': 'd' * 32}), content_type='application/json')
        self.assertTrue(renewed_owner.json()['is_owner'])
        self.assertFalse(third_session.json()['is_owner'])

    def test_audio_preference_can_be_initialized_once_and_updated(self):
        with patch('obywatele.views.audio._broadcast_citizens_audio_mute') as broadcast:
            first = self.client.post(self.preference_url, json.dumps({'muted': False, 'initialize': True}), content_type='application/json')
            second = self.client.post(self.preference_url, json.dumps({'muted': True, 'initialize': True}), content_type='application/json')
            updated = self.client.post(self.preference_url, json.dumps({'muted': True}), content_type='application/json')

        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), {'muted': False, 'preference_configured': True, 'joined': False, 'disconnect_generation': 0})
        self.assertFalse(second.json()['muted'])
        self.assertTrue(updated.json()['muted'])
        self.assertTrue(Uzytkownik.objects.get(uid=self.user).citizens_audio_muted)
        self.assertEqual(broadcast.call_args_list, [call(self.user.pk, False), call(self.user.pk, True)])

    def test_audio_joined_preference_is_persisted(self):
        with patch('obywatele.views.audio._broadcast_citizens_audio_mute'):
            response = self.client.post(self.preference_url, json.dumps({'muted': False, 'joined': True, 'disconnect_generation': 0}), content_type='application/json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['joined'])
        self.assertTrue(Uzytkownik.objects.get(uid=self.user).citizens_audio_joined)
        repeated = self.client.post(self.preference_url, json.dumps({'muted': False, 'joined': True, 'disconnect_generation': 0}), content_type='application/json')
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(self.client.get(self.preference_url).json()['joined'])

    def test_audio_joined_preference_rejects_a_stale_disconnect_generation(self):
        profile = self.user.uzytkownik
        profile.citizens_audio_disconnect_generation = 2
        profile.save(update_fields=['citizens_audio_disconnect_generation'])

        response = self.client.post(self.preference_url, json.dumps({'muted': False, 'joined': True, 'disconnect_generation': 1}), content_type='application/json')

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'error': 'session_expired', 'disconnect_generation': 2})
        self.assertFalse(Uzytkownik.objects.get(uid=self.user).citizens_audio_joined)

    def test_audio_preference_rejects_non_boolean_values(self):
        response = self.client.post(self.preference_url, json.dumps({'muted': 'false'}), content_type='application/json')

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(self.user.uzytkownik.citizens_audio_muted)

    def test_audio_joined_preference_cannot_be_cleared_outside_leave_all(self):
        response = self.client.post(self.preference_url, json.dumps({'muted': True, 'joined': False}), content_type='application/json')

        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.user.uzytkownik.citizens_audio_joined)

    def test_leave_all_increments_generation_broadcasts_and_removes_room_sessions(self):
        profile = self.user.uzytkownik
        profile.citizens_audio_joined = True
        profile.save(update_fields=['citizens_audio_joined'])
        update_citizens_audio_session('citizens-audio-1', 'a' * 32, self.user.pk, citizens_audio_presence_key(self.user.pk), True, True)
        with patch('obywatele.views.audio._broadcast_citizens_audio_disconnect') as broadcast, patch('obywatele.views.audio._remove_citizens_audio_user_participants') as remove_sessions:
            response = self.client.post(self.leave_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'disconnect_generation': 1})
        profile = Uzytkownik.objects.get(uid=self.user)
        self.assertEqual(profile.citizens_audio_disconnect_generation, 1)
        self.assertFalse(profile.citizens_audio_joined)
        broadcast.assert_called_once_with(self.user.pk, 1)
        remove_sessions.assert_called_once_with(self.user.pk)
        self.assertEqual(self.client.get(self.presence_url).json()['ready_account_count'], 0)

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes', LIVEKIT_INSTANCE_NUMBER='1')
    def test_remove_sessions_targets_only_this_user_and_all_its_tabs(self):
        other_user = User.objects.create_user(username='voice-other', password='secret', is_active=True)
        own_key = citizens_audio_presence_key(self.user.pk)
        other_key = citizens_audio_presence_key(other_user.pk)
        participant_response = MagicMock()
        participant_response.json.return_value = {
            'participants': [{'identity': f'citizens-audio-{own_key}-firsttab'}, {'identity': f'citizens-audio-{own_key}-mobile'}, {'identity': f'citizens-audio-{other_key}-tab'}]
        }
        removal_response = MagicMock()

        with (
            patch('obywatele.views.audio._get_citizens_audio_room_service_credentials', return_value=('citizens-audio-1', 'https://voice.example.test', {'Authorization': 'Bearer test'})),
            patch('httpx.post', side_effect=[participant_response, removal_response, removal_response]) as api_post,
        ):
            _remove_citizens_audio_user_participants(self.user.pk)

        self.assertEqual(api_post.call_count, 3)
        removed_identities = [call.kwargs['json']['identity'] for call in api_post.call_args_list[1:]]
        self.assertEqual(removed_identities, [f'citizens-audio-{own_key}-firsttab', f'citizens-audio-{own_key}-mobile'])

    @override_settings(
        LIVEKIT_URL='wss://livekit.wikikracja.pl',
        LIVEKIT_API_URL='http://livekit.livekit.svc.cluster.local:7880',
        LIVEKIT_API_KEY='test-key',
        LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes',
        LIVEKIT_INSTANCE_NUMBER='1',
    )
    def test_room_service_uses_internal_api_url_when_configured(self):
        credentials = _get_citizens_audio_room_service_credentials()

        self.assertIsNotNone(credentials)
        self.assertEqual(credentials[0], 'citizens-audio-1')
        self.assertEqual(credentials[1], 'http://livekit.livekit.svc.cluster.local:7880')

    @override_settings(
        LIVEKIT_URL='wss://livekit.wikikracja.pl',
        LIVEKIT_API_URL='https://user:password@livekit.wikikracja.pl',
        LIVEKIT_API_KEY='test-key',
        LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes',
        LIVEKIT_INSTANCE_NUMBER='1',
    )
    def test_room_service_rejects_api_url_with_embedded_credentials(self):
        self.assertIsNone(_get_citizens_audio_room_service_credentials())

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes', LIVEKIT_INSTANCE_NUMBER='23')
    def test_presence_reports_ready_accounts_and_microphone_state_independently_without_duplicate_sessions(self):
        other_user = User.objects.create_user(username='voice-listener', password='secret', is_active=True)
        cache.delete('citizens-audio-23:ready-sessions')
        cache.delete('citizens-audio-23:ready-sessions:aggregate')
        own_key = citizens_audio_presence_key(self.user.pk)
        other_key = citizens_audio_presence_key(other_user.pk)
        update_citizens_audio_session('citizens-audio-23', 'c' * 32, self.user.pk, own_key, True, False)
        update_citizens_audio_session('citizens-audio-23', 'd' * 32, other_user.pk, other_key, True, True)
        update_citizens_audio_session('citizens-audio-23', 'e' * 32, other_user.pk, other_key, True, False)

        response = self.client.get(self.presence_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'present': True,
                'presence_keys': [other_key],
                'microphone_states': {other_key: True},
                'qualities': {},
                'ready_account_count': 2,
                'room_active': True,
                'floor': {'speaker_key': '', 'expires_in_ms': 0, 'updated_at': 0},
            },
        )
        update_citizens_audio_session('citizens-audio-23', 'd' * 32, other_user.pk, other_key, True, False)
        state = self.client.get(self.presence_url).json()
        self.assertTrue(state['room_active'])
        self.assertFalse(state['microphone_states'][other_key])

    def test_presence_reports_self_reported_connection_quality_and_excludes_own(self):
        other_user = User.objects.create_user(username='voice-quality-other', password='secret', is_active=True)
        own_key = citizens_audio_presence_key(self.user.pk)
        other_key = citizens_audio_presence_key(other_user.pk)
        update_citizens_audio_session('citizens-audio-1', 'c' * 32, self.user.pk, own_key, True, True, connection_quality='excellent')
        update_citizens_audio_session('citizens-audio-1', 'd' * 32, other_user.pk, other_key, True, False, connection_quality='poor')

        response = self.client.get(self.presence_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['qualities'], {other_key: 'poor'})

    def test_presence_reports_worst_self_reported_quality_across_sessions(self):
        other_user = User.objects.create_user(username='voice-quality-multi', password='secret', is_active=True)
        other_key = citizens_audio_presence_key(other_user.pk)
        update_citizens_audio_session('citizens-audio-1', 'd' * 32, other_user.pk, other_key, True, False, connection_quality='excellent')
        update_citizens_audio_session('citizens-audio-1', 'e' * 32, other_user.pk, other_key, True, False, connection_quality='poor')

        self.assertEqual(self.client.get(self.presence_url).json()['qualities'], {other_key: 'poor'})

    def test_floor_first_speaker_wins_until_the_grace_period_expires(self):
        other_user = User.objects.create_user(username='voice-floor-other', password='secret', is_active=True)
        own_session = 'a' * 32
        other_session = 'b' * 32
        own_key = citizens_audio_presence_key(self.user.pk)
        other_key = citizens_audio_presence_key(other_user.pk)
        update_citizens_audio_session('citizens-audio-1', own_session, self.user.pk, own_key, True, False)
        update_citizens_audio_session('citizens-audio-1', other_session, other_user.pk, other_key, True, False)
        other_client = Client()
        other_client.force_login(other_user)

        first = self.client.post(self.floor_url, json.dumps({'session_id': own_session, 'speaking': True}), content_type='application/json')
        blocked = other_client.post(self.floor_url, json.dumps({'session_id': other_session, 'speaking': True}), content_type='application/json')

        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.json()['granted'])
        self.assertEqual(first.json()['speaker_key'], own_key)
        self.assertGreater(first.json()['expires_in_ms'], 0)
        self.assertEqual(blocked.status_code, 200)
        self.assertFalse(blocked.json()['granted'])
        self.assertEqual(blocked.json()['speaker_key'], own_key)

        state = cache.get('citizens-audio-1:floor')
        state['expires_at'] = 0
        cache.set('citizens-audio-1:floor', state)
        takeover = other_client.post(self.floor_url, json.dumps({'session_id': other_session, 'speaking': True}), content_type='application/json')

        self.assertEqual(takeover.status_code, 200)
        self.assertTrue(takeover.json()['granted'])
        self.assertEqual(takeover.json()['speaker_key'], other_key)

    def test_floor_release_allows_the_next_speaker_immediately(self):
        other_user = User.objects.create_user(username='voice-floor-release-other', password='secret', is_active=True)
        own_session = 'a' * 32
        other_session = 'b' * 32
        own_key = citizens_audio_presence_key(self.user.pk)
        other_key = citizens_audio_presence_key(other_user.pk)
        update_citizens_audio_session('citizens-audio-1', own_session, self.user.pk, own_key, True, False)
        update_citizens_audio_session('citizens-audio-1', other_session, other_user.pk, other_key, True, False)
        other_client = Client()
        other_client.force_login(other_user)
        self.client.post(self.floor_url, json.dumps({'session_id': own_session, 'speaking': True}), content_type='application/json')

        released = self.client.post(self.floor_url, json.dumps({'session_id': own_session, 'speaking': False}), content_type='application/json')
        takeover = other_client.post(self.floor_url, json.dumps({'session_id': other_session, 'speaking': True}), content_type='application/json')

        self.assertEqual(released.status_code, 200)
        self.assertEqual(released.json()['speaker_key'], '')
        self.assertEqual(released.json()['expires_in_ms'], 0)
        self.assertTrue(takeover.json()['granted'])
        self.assertEqual(takeover.json()['speaker_key'], other_key)

    def test_floor_rejects_invalid_payloads(self):
        for payload in ({}, {'session_id': 'A' * 32, 'speaking': True}, {'session_id': 'a' * 32, 'speaking': 'true'}):
            response = self.client.post(self.floor_url, json.dumps(payload), content_type='application/json')
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(), {'error': 'invalid_floor'})

    def test_floor_rejects_a_session_that_is_not_ready_in_the_room(self):
        response = self.client.post(self.floor_url, json.dumps({'session_id': 'a' * 32, 'speaking': True}), content_type='application/json')

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'error': 'session_expired'})

    def test_presence_includes_the_current_floor_state(self):
        other_user = User.objects.create_user(username='voice-floor-presence-other', password='secret', is_active=True)
        own_session = 'a' * 32
        own_key = citizens_audio_presence_key(self.user.pk)
        update_citizens_audio_session('citizens-audio-1', own_session, self.user.pk, own_key, True, False)
        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), True, False)
        self.client.post(self.floor_url, json.dumps({'session_id': own_session, 'speaking': True}), content_type='application/json')

        response = self.client.get(self.presence_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['floor']['speaker_key'], own_key)
        self.assertGreater(response.json()['floor']['expires_in_ms'], 0)

    def test_audio_session_accepts_valid_connection_quality_and_rejects_invalid(self):
        payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0, 'connection_quality': 'good'}
        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)

        payload['connection_quality'] = 'loud'
        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_audio_session_requires_two_ready_accounts_but_not_an_unmuted_microphone(self):
        session_id = 'a' * 32
        payload = {'session_id': session_id, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0}
        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['room_active'])
        self.assertNotIn('presence_keys', response.json())

        other_user = User.objects.create_user(username='voice-quorum-other', password='secret', is_active=True)
        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), True, False)
        self.assertTrue(self.client.get(self.presence_url).json()['room_active'])

        payload['microphone_enabled'] = False
        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['room_active'])

        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), False, False)
        self.assertFalse(self.client.get(self.presence_url).json()['room_active'])

    def test_audio_session_reports_worst_connection_quality_per_account(self):
        other_user = User.objects.create_user(username='voice-quality-other', password='secret', is_active=True)
        own_key = citizens_audio_presence_key(self.user.pk)
        other_key = citizens_audio_presence_key(other_user.pk)
        update_citizens_audio_session('citizens-audio-1', 'a' * 32, self.user.pk, own_key, True, True, connection_quality='excellent')
        update_citizens_audio_session('citizens-audio-1', 'b' * 32, other_user.pk, other_key, True, False, connection_quality='good')
        update_citizens_audio_session('citizens-audio-1', 'c' * 32, other_user.pk, other_key, True, False, connection_quality='poor')
        update_citizens_audio_session('citizens-audio-1', 'd' * 32, other_user.pk, other_key, True, False, connection_quality=None)

        response = self.client.get(self.presence_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['qualities'], {other_key: 'poor'})

    def test_audio_session_accepts_reported_connection_quality(self):
        payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0, 'connection_quality': 'good'}
        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)

    def test_audio_session_rejects_invalid_connection_quality(self):
        payload = {'session_id': 'a' * 32, 'ready': True, 'microphone_enabled': True, 'disconnect_generation': 0, 'connection_quality': 'amazing'}
        response = self.client.post(self.session_url, json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 400)

    @override_settings(LIVEKIT_INSTANCE_NUMBER='23')
    def test_audio_room_state_group_isolated_by_instance_number(self):
        self.assertEqual(citizens_audio_room_state_group_name(), 'citizens_audio_state_23')

    @override_settings(LIVEKIT_INSTANCE_NUMBER='23')
    def test_audio_room_and_state_group_share_validated_instance_number(self):
        self.assertEqual(citizens_audio_room_name(), 'citizens-audio-23')
        self.assertEqual(citizens_audio_room_state_group_name(), 'citizens_audio_state_23')

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes', LIVEKIT_INSTANCE_NUMBER='42')
    def test_token_room_uses_the_configured_instance_number(self):
        other_user = User.objects.create_user(username='voice-ready-other-42', password='secret', is_active=True)
        session_id = 'a' * 32
        update_citizens_audio_session('citizens-audio-42', session_id, self.user.pk, citizens_audio_presence_key(self.user.pk), True, True)
        update_citizens_audio_session('citizens-audio-42', 'b' * 32, other_user.pk, citizens_audio_presence_key(other_user.pk), True, False)
        response = self.client.get(self.url, {'session_id': session_id})

        self.assertEqual(response.status_code, 200)
        claims = jwt.decode(response.json()['token'], 'test-secret-key-for-voice-chat-jwt-32-bytes', algorithms=['HS256'])
        self.assertEqual(claims['video']['room'], 'citizens-audio-42')

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='test-key', LIVEKIT_API_SECRET='test-secret-key-for-voice-chat-jwt-32-bytes', LIVEKIT_INSTANCE_NUMBER='')
    def test_token_is_unavailable_without_an_instance_number(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'error': 'audio_unavailable'})

    @override_settings(LIVEKIT_URL='', LIVEKIT_API_KEY='', LIVEKIT_API_SECRET='')
    def test_presence_is_false_when_livekit_is_not_configured(self):
        with patch('httpx.post') as api_post:
            response = self.client.get(self.presence_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {'present': False, 'presence_keys': [], 'microphone_states': {}, 'qualities': {}, 'ready_account_count': 0, 'room_active': False, 'floor': {'speaker_key': '', 'expires_in_ms': 0, 'updated_at': 0}},
        )
        api_post.assert_not_called()

    @override_settings(LIVEKIT_URL='wss://voice.example.test', LIVEKIT_API_KEY='', LIVEKIT_API_SECRET='')
    def test_missing_livekit_credentials_disable_room_without_exposing_details(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'error': 'audio_unavailable'})

    def test_anonymous_user_cannot_get_a_room_token(self):
        self.client.logout()

        response = self.client.get(self.url)
        presence_response = self.client.get(self.presence_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(presence_response.status_code, 302)

    def test_audio_controller_is_available_on_other_authenticated_pages(self):
        response = self.client.get(reverse('obywatele:my_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'hx-boost="true"')
        self.assertContains(response, '/static/htmx.min.js')
        self.assertContains(response, '/static/home/js/base-boot.js')
        self.assertContains(response, 'id="citizens-audio-controls" hx-preserve')
        self.assertContains(response, 'id="global-citizens-audio-join" type="button"')
        self.assertContains(response, 'id="global-citizens-audio-mute" type="button"')
        self.assertContains(response, 'data-quality-label-excellent="Bardzo dobra jakość połączenia"')
        self.assertNotContains(response, 'id="global-citizens-audio-quality"')
        self.assertNotContains(response, 'id="citizens-audio-tracks"')
        self.assertContains(response, 'id="citizens-audio-controller-script"')
        self.assertContains(response, 'obywatele/js/citizens_list_helpers.js', count=1)
        self.assertContains(response, 'obywatele/js/citizens_list.js', count=1)
        self.assertNotContains(response, 'id="citizens-audio-chat"')
        rendered_html = response.content.decode()
        helpers_position = rendered_html.index('obywatele/js/citizens_list_helpers.js')
        controller_position = rendered_html.index('obywatele/js/citizens_list.js')
        self.assertLess(helpers_position, controller_position)
        breadcrumb_position = rendered_html.index('class="tw-topbar-breadcrumb"')
        audio_button_position = rendered_html.index('id="global-citizens-audio-mute"')
        search_position = rendered_html.index('id="topbar-search-wrapper"')
        self.assertLess(breadcrumb_position, audio_button_position)
        self.assertLess(audio_button_position, search_position)
        join_button_markup = rendered_html.split('<button id="global-citizens-audio-join"', 1)[1].split('</button>', 1)[0]
        self.assertIn('tw-w-8 tw-h-8 tw-p-0 tw-flex-none', join_button_markup)
        self.assertNotIn('sm:tw-w-10 sm:tw-h-10', join_button_markup)
        self.assertIn('data-initial-joined="false"', join_button_markup)
        self.assertIn('fa-volume-high', join_button_markup)
        self.assertIn('fa-volume-xmark tw-text-base tw-text-danger', join_button_markup)
        profile = self.user.uzytkownik
        profile.citizens_audio_joined = True
        profile.save(update_fields=['citizens_audio_joined'])
        rendered_html = self.client.get(reverse('obywatele:my_profile')).content.decode()
        join_button_markup = rendered_html.split('<button id="global-citizens-audio-join"', 1)[1].split('</button>', 1)[0]
        self.assertIn('data-initial-joined="true"', join_button_markup)
        button_markup = rendered_html.split('<button id="global-citizens-audio-mute"', 1)[1].split('</button>', 1)[0]
        self.assertIn('tw-w-8 tw-h-8 tw-p-0 tw-flex-none', button_markup)
        self.assertNotIn('sm:tw-w-10 sm:tw-h-10', button_markup)
        visible_button_content = button_markup.split('>', 1)[1]
        self.assertNotIn('Microphone', visible_button_content)
        self.assertEqual(visible_button_content.count('<i'), 4)
        self.assertIn('data-microphone-floor-label=', button_markup)
        self.assertIn('data-microphone-blocked-label=', button_markup)
        self.assertIn('fa-microphone-lines', visible_button_content)
        self.assertIn('fa-microphone-lines-slash', visible_button_content)


class CitizenListViewTest(TestCase):
    def test_stepper_shows_citizen_and_candidate_counts(self):
        viewer = User.objects.create_user(username='stepper-viewer', password='secret', first_name='Jan', last_name='Kowalski', is_active=True)
        User.objects.create_user(username='stepper-citizen', password='secret', is_active=True)
        for index in range(3):
            User.objects.create_user(username=f'stepper-candidate-{index}', password='secret', is_active=False)
        self.client.force_login(viewer)

        response = self.client.get(reverse('obywatele:obywatele'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="citizens-audio-chat"')
        self.assertContains(response, 'Mikrofon wyłączony')
        self.assertContains(response, f'data-token-url="{reverse("obywatele:citizens_audio_token")}"')
        self.assertContains(response, f'data-preference-url="{reverse("obywatele:citizens_audio_preference")}"')
        self.assertContains(response, f'data-leave-url="{reverse("obywatele:citizens_audio_leave_all")}"')
        self.assertContains(response, f'data-session-url="{reverse("obywatele:citizens_audio_session")}"')
        self.assertContains(response, f'data-floor-url="{reverse("obywatele:citizens_audio_floor")}"')
        self.assertContains(response, f'data-audio-presence-url="{reverse("obywatele:citizens_audio_presence")}"')
        self.assertContains(response, 'id="citizens-audio-sidebar-indicator"')
        self.assertContains(response, 'id="global-citizens-audio-mute"')
        self.assertContains(response, 'id="global-citizens-audio-join"')
        self.assertContains(response, 'data-citizens-audio-mute', count=1)
        self.assertContains(response, 'obywatele/js/citizens_list.js', count=1)
        self.assertNotContains(response, 'id="citizens-audio-mute"')
        self.assertNotContains(response, 'id="citizens-audio-join"')
        self.assertContains(response, f'data-voice-listener-key="{citizens_audio_presence_key(viewer.pk)}"', count=2)
        self.assertContains(response, f'data-voice-microphone-key="{citizens_audio_presence_key(viewer.pk)}"', count=2)
        self.assertContains(response, f'data-voice-quality-key="{citizens_audio_presence_key(viewer.pk)}"', count=2)
        self.assertContains(response, 'class="tw-stepper-step-count">2</span>')
        self.assertContains(response, 'class="tw-stepper-step-count">3</span>')
        rendered_html = response.content.decode()
        profile_url = reverse('obywatele:obywatele_szczegoly', args=[viewer.pk])
        list_name_position = rendered_html.index(f'<a href="{profile_url}" class="tw-min-w-0 tw-truncate tw-citizen-name tw-text-primary">Jan Kowalski</a>')
        list_speaker_position = rendered_html.index('<span data-voice-listener-key=', list_name_position)
        grid_position = rendered_html.index('id="citizens-grid-view"')
        grid_link_position = rendered_html.index(f'<a href="{profile_url}"', grid_position)
        grid_name_position = rendered_html.index('>Kowalski</span>', grid_link_position)
        grid_speaker_position = rendered_html.index('<span data-voice-listener-key=', grid_name_position)
        self.assertLess(list_speaker_position, rendered_html.index('</span></span>', list_name_position))
        self.assertLess(grid_speaker_position, rendered_html.index('</a>', grid_link_position))

    def test_name_hiding_toggle_and_marks_render_on_both_lists(self):
        viewer = User.objects.create_user(username='privacy-viewer', password='secret', first_name='Jan', last_name='Kowalski', is_active=True)
        User.objects.create_user(username='privacy-candidate', password='secret', first_name='Anna', last_name='Nowak', is_active=False)
        self.client.force_login(viewer)

        for url in (reverse('obywatele:obywatele'), reverse('obywatele:poczekalnia')):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'data-citizen-names-toggle', count=1)
            self.assertContains(response, 'aria-pressed="false"')
            self.assertContains(response, 'tw-citizen-name')

    def test_name_hiding_marks_render_on_detail_view(self):
        citizen = User.objects.create_user(username='privacy-detail-citizen', password='secret', first_name='Jan', last_name='Kowalski', is_active=True)
        citizen.uzytkownik.phone = '+48123123123'
        citizen.uzytkownik.save()
        candidate = User.objects.create_user(username='privacy-detail-candidate', password='secret', first_name='Anna', last_name='Nowak', is_active=False)
        viewer = User.objects.create_user(username='privacy-detail-viewer', password='secret', is_active=True)
        self.client.force_login(viewer)

        for subject in (citizen, candidate):
            response = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': subject.pk}))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'tw-citizen-name', count=5)
            self.assertContains(response, 'tw-citizen-name">%s</h1>' % subject.get_full_name().title())
            self.assertContains(response, 'tw-citizen-name">%s</p>' % subject.username)
            self.assertContains(response, 'tw-break-words tw-citizen-name')
            self.assertContains(response, 'md:tw-col-span-8 tw-citizen-name')

        response = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': viewer.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'tw-citizen-name', count=6)
        self.assertContains(response, '<span class="tw-citizen-name">%s</span>' % viewer.username)

    def test_citizen_activity_tabs_are_removed(self):
        citizen = User.objects.create_user(username='detail-citizen', password='secret', is_active=True)
        viewer = User.objects.create_user(username='detail-viewer', password='secret', is_active=True)
        self.client.force_login(viewer)
        detail_url = reverse('obywatele:obywatele_szczegoly', kwargs={'pk': citizen.pk})

        response = self.client.get(detail_url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'tw-citizen-section-btn')
        for tab in ('zadania', 'czaty', 'aktywnosc', 'zalozono'):
            self.assertNotContains(response, f'id="section-{tab}"')
            self.assertEqual(self.client.get(f'{detail_url}{tab}/').status_code, 404)

    def test_citizen_detail_removes_embedded_chat_and_enlarges_dm_link(self):
        citizen = User.objects.create_user(username='chatless-citizen', password='secret', is_active=True)
        viewer = User.objects.create_user(username='chatless-viewer', password='secret', is_active=True)
        self.client.force_login(viewer)
        self.assertIsNone(Room.find_with_users(viewer, citizen))

        response = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': citizen.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'tw-ec-section')
        self.assertNotContains(response, 'tw-embedded-chat')
        self.assertContains(response, 'class="tw-chat-link tw-text-sm tw-px-2 tw-py-1"')
        self.assertIsNone(Room.find_with_users(viewer, citizen))

        room = Room.get_or_create_for_users(viewer, citizen)
        Message.objects.create(room=room, sender=citizen, text='Unread direct message')
        response = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': citizen.pk}))
        self.assertContains(response, '<span class="tw-chat-count">1</span>')

    def test_grid_cards_include_only_active_tasks_coordinated_by_each_citizen(self):
        citizen = User.objects.create_user(username='coordinator', password='secret', is_active=True)
        other = User.objects.create_user(username='other-coordinator', password='secret', is_active=True)
        User.objects.create_user(username='empty-coordinator', password='secret', is_active=True)
        active_task = Task.objects.create(title='Active coordinated task', assigned_to=citizen)
        long_task_title = 'A very long coordinated task title ' * 4
        long_task = Task.objects.create(title=long_task_title, assigned_to=citizen)
        third_task = Task.objects.create(title='Third coordinated task', assigned_to=citizen)
        fourth_task = Task.objects.create(title='Fourth coordinated task', assigned_to=citizen)
        completed_task = Task.objects.create(title='Completed coordinated task', assigned_to=citizen, status=Task.Status.COMPLETED)
        Task.objects.create(title='Other person task', assigned_to=other)
        TaskVote.objects.create(task=active_task, user=other, value=TaskVote.Value.DOWN)
        TaskVote.objects.create(task=long_task, user=other, value=TaskVote.Value.UP)
        TaskVote.objects.create(task=fourth_task, user=other, value=TaskVote.Value.DOWN)
        self.client.force_login(other)

        response = self.client.get(reverse('obywatele:obywatele'))

        self.assertEqual(response.status_code, 200)
        citizen_row = next(user for user in response.context['uid'] if user.pk == citizen.pk)
        self.assertEqual(list(citizen_row.coordinated_tasks), [long_task, third_task, active_task])
        self.assertContains(response, _('Business'))
        self.assertContains(response, _('Job'))
        self.assertContains(response, '<span>-</span>', count=3)
        self.assertContains(response, active_task.title)
        self.assertContains(response, reverse('tasks:detail', kwargs={'pk': active_task.pk}))
        self.assertContains(response, long_task_title)
        self.assertContains(response, 'tw-block tw-w-full tw-min-w-0 tw-max-w-full tw-truncate')
        self.assertContains(response, f'title="{long_task_title}"')
        self.assertNotContains(response, fourth_task.title)
        self.assertNotContains(response, completed_task.title)

    def test_citizen_detail_highlights_citizens_stepper(self):
        citizen = User.objects.create_user(username='stepper-citizen', password='secret', is_active=True)
        citizen.uzytkownik.street = 'Długa'
        citizen.uzytkownik.house_number = '12A'
        citizen.uzytkownik.apartment_number = '4'
        citizen.uzytkownik.save()
        viewer = User.objects.create_user(username='stepper-viewer', password='secret', is_active=True)
        self.client.force_login(viewer)
        response = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': citizen.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="tw-stepper-step-wrap tw-active"')
        self.assertContains(response, 'Długa 12A')
        self.assertContains(response, _('Apartment number'))
        self.assertContains(response, '>4</dd>')

    def test_inactive_candidate_detail_hides_apartment_number(self):
        candidate = User.objects.create_user(username='address-candidate', is_active=False)
        candidate.uzytkownik.street = 'Main Street'
        candidate.uzytkownik.house_number = '7'
        candidate.uzytkownik.apartment_number = '9'
        candidate.uzytkownik.save()
        viewer = User.objects.create_user(username='candidate-detail-viewer', is_active=True)
        self.client.force_login(viewer)

        response = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': candidate.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Main Street 7')
        self.assertContains(response, _('Apartment number'))
        self.assertNotContains(response, '>9</dd>')

    def test_low_reputation_badge_is_shown_in_list_and_grid(self):
        viewer = User.objects.create_user(username='low-reputation-viewer', password='secret', is_active=True)
        citizen = User.objects.create_user(username='high-reputation-citizen', password='secret', is_active=True)
        Rate.objects.create(kandydat=citizen.uzytkownik, obywatel=viewer.uzytkownik, rate=2)
        self.client.force_login(viewer)

        with patch('obywatele.views.citizens.required_reputation', return_value=0):
            response = self.client.get(reverse('obywatele:obywatele'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'title="{_("This person has low reputation points")}"', count=2)
        citizens = {user.username: user for user in response.context['uid']}
        self.assertTrue(citizens[viewer.username].near_threshold)
        self.assertFalse(citizens[citizen.username].near_threshold)

    def test_list_and_grid_show_current_users_acceptance_of_each_citizen(self):
        viewer = User.objects.create_user(username='acceptance-viewer', password='secret', is_active=True)
        supported = User.objects.create_user(username='supported-citizen', is_active=True)
        opposed = User.objects.create_user(username='opposed-citizen', is_active=True)
        neutral = User.objects.create_user(username='neutral-citizen', is_active=True)
        unrated = User.objects.create_user(username='unrated-citizen', is_active=True)
        Rate.objects.create(kandydat=supported.uzytkownik, obywatel=viewer.uzytkownik, rate=2)
        Rate.objects.create(kandydat=opposed.uzytkownik, obywatel=viewer.uzytkownik, rate=-2)
        Rate.objects.create(kandydat=neutral.uzytkownik, obywatel=viewer.uzytkownik, rate=0)
        self.client.force_login(viewer)

        response = self.client.get(reverse('obywatele:obywatele'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'title="{_("You support this person")}"', count=2)
        self.assertContains(response, f'title="{_("You do not support this person")}"', count=2)
        self.assertContains(response, f'title="{_("You are neutral about this person")}"', count=2)
        self.assertContains(response, 'fa-question', count=2)
        self.assertContains(response, f'title="{_("What is your attitude towards this person?")}"', count=2)
        citizens = {user.username: user for user in response.context['uid']}
        self.assertEqual(citizens[supported.username].personal_acceptance, 1)
        self.assertEqual(citizens[opposed.username].personal_acceptance, -1)
        self.assertEqual(citizens[neutral.username].personal_acceptance, 0)
        self.assertTrue(citizens[neutral.username].personal_rated)
        self.assertEqual(citizens[unrated.username].personal_acceptance, 0)
        self.assertFalse(citizens[unrated.username].personal_rated)
        self.assertEqual(citizens[viewer.username].personal_acceptance, 0)

    def test_list_and_grid_show_pending_deletion_badge(self):
        viewer = User.objects.create_user(username='deletion-viewer', password='secret', is_active=True)
        citizen = User.objects.create_user(username='deletion-citizen', password='secret', is_active=True)
        DeletionRequest.objects.create(user=citizen, scheduled_for=django_timezone.now() + timedelta(days=1))
        self.client.force_login(viewer)

        response = self.client.get(reverse('obywatele:obywatele'))

        self.assertContains(response, f'title="{_("This person has requested account deletion")}"', count=2)

    def test_chat_button_shows_exact_unread_dm_count(self):
        viewer = User.objects.create_user(username='dm-viewer', password='secret', is_active=True)
        citizen = User.objects.create_user(username='dm-citizen', password='secret', is_active=True)
        room = Room.get_or_create_for_users(viewer, citizen)
        read_message = Message.objects.create(room=room, sender=citizen, text='Read')
        Message.objects.create(room=room, sender=citizen, text='Unread')
        MessageReadBy.objects.create(message=read_message, user=viewer)
        self.client.force_login(viewer)

        response = self.client.get(reverse('obywatele:obywatele'))

        citizen_row = next(user for user in response.context['uid'] if user.pk == citizen.pk)
        self.assertEqual(citizen_row.dm_unread_count, 1)
        self.assertContains(response, '<span class="tw-chat-count">1</span>')


class CitizenPresenceFilterTest(TestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(username='presence-filter-viewer', is_active=True)
        now = django_timezone.now()
        self.online = self._create_with_presence('presence-filter-online', timedelta(minutes=1), 'app', now)
        self.recent = self._create_with_presence('presence-filter-recent', timedelta(days=1), 'push', now)
        self.inactive = self._create_with_presence('presence-filter-inactive', timedelta(days=8), 'app', now)
        self.no_signal = User.objects.create_user(username='presence-filter-no-signal', is_active=True)
        self.login_only = User.objects.create_user(username='presence-filter-login-only', is_active=True)
        User.objects.filter(pk=self.login_only.pk).update(last_login=now)
        self.login_only.uzytkownik.last_presence_at = now - timedelta(days=8)
        self.login_only.uzytkownik.save(update_fields=['last_presence_at'])
        self.client.force_login(self.viewer)

    @staticmethod
    def _create_with_presence(username, age, source, now):
        user = User.objects.create_user(username=username, is_active=True)
        profile = user.uzytkownik
        profile.last_presence_at = now - age
        profile.last_presence_source = source
        profile.save(update_fields=['last_presence_at', 'last_presence_source'])
        return user

    def _filtered_usernames(self, value):
        response = self.client.get(reverse('obywatele:obywatele'), {'aktywnosc': value})
        self.assertEqual(response.status_code, 200)
        return {user.username for user in response.context['uid'] if user.pk != self.viewer.pk}

    def test_filter_uses_app_and_push_presence_instead_of_last_login(self):
        self.assertEqual(self._filtered_usernames('online'), {self.online.username})
        self.assertEqual(self._filtered_usernames('7d'), {self.recent.username})
        self.assertEqual(self._filtered_usernames('nieaktywni'), {self.inactive.username, self.login_only.username, self.no_signal.username})

    def test_legacy_thirty_day_filter_is_removed(self):
        response = self.client.get(reverse('obywatele:obywatele'), {'aktywnosc': '30d'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['aktywnosc'], '')
        response = self.client.get(reverse('obywatele:obywatele'))
        self.assertContains(response, 'Nieaktywni 7+ dni')
        self.assertNotContains(response, 'Aktywni 30 dni')

    def test_partial_returns_only_replaceable_list_content(self):
        response = self.client.get(reverse('obywatele:obywatele'), {'aktywnosc': 'online', 'partial': '1'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'obywatele/_citizens_list_content.html')
        self.assertContains(response, 'id="citizens-list-view"')
        self.assertNotContains(response, 'Szukaj użytkownika')


class CitizenDetailNavigationTest(TestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(username='citizen-nav-viewer', is_active=True)
        self.client.force_login(self.viewer)

    def _active_citizen(self, username, joined_days, presence_age):
        user = User.objects.create_user(username=username, is_active=True)
        profile = user.uzytkownik
        profile.data_przyjecia = django_timezone.localdate() - timedelta(days=joined_days)
        profile.last_presence_at = django_timezone.now() - presence_age
        profile.last_presence_source = 'app'
        profile.save(update_fields=['data_przyjecia', 'last_presence_at', 'last_presence_source'])
        return user

    def test_detail_navigation_follows_presence_filtered_list_and_preserves_filter(self):
        newest = self._active_citizen('citizen-nav-newest', 1, timedelta(minutes=1))
        self._active_citizen('citizen-nav-filtered-out', 2, timedelta(days=8))
        oldest = self._active_citizen('citizen-nav-oldest', 3, timedelta(minutes=1))
        params = {'aktywnosc': 'online'}

        list_response = self.client.get(reverse('obywatele:obywatele'), params)
        newest_detail = reverse('obywatele:obywatele_szczegoly', args=[newest.pk])
        self.assertContains(list_response, f'href="{newest_detail}?aktywnosc=online"')

        response = self.client.get(reverse('obywatele:obywatele_szczegoly', args=[oldest.pk]), params)
        self.assertEqual(response.context['previous_url'], f'{newest_detail}?aktywnosc=online')
        viewer_detail = reverse('obywatele:obywatele_szczegoly', args=[self.viewer.pk])
        self.assertEqual(response.context['next_url'], f'{viewer_detail}?aktywnosc=online')

        partial = self.client.get(reverse('obywatele:obywatele'), {'aktywnosc': 'online', 'partial': '1'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertNotContains(partial, 'partial=1')

    def test_waiting_room_detail_navigation_and_list_follow_join_order(self):
        now = django_timezone.now()
        candidates = {}
        for suffix, age in (('oldest', 3), ('middle', 2), ('newest', 1)):
            user = User.objects.create_user(username=f'candidate-nav-{suffix}', is_active=False)
            User.objects.filter(pk=user.pk).update(date_joined=now - timedelta(days=age))
            user.refresh_from_db()
            candidates[suffix] = user

        list_response = self.client.get(reverse('obywatele:poczekalnia'))
        content = list_response.content.decode()
        self.assertLess(content.index(candidates['newest'].username), content.index(candidates['middle'].username))
        self.assertLess(content.index(candidates['middle'].username), content.index(candidates['oldest'].username))

        response = self.client.get(reverse('obywatele:poczekalnia_szczegoly', args=[candidates['middle'].pk]))
        self.assertEqual(response.context['previous_url'], reverse('obywatele:poczekalnia_szczegoly', args=[candidates['newest'].pk]))
        self.assertEqual(response.context['next_url'], reverse('obywatele:poczekalnia_szczegoly', args=[candidates['oldest'].pk]))


class PersonPushMuteViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='push-muter', password='secret', is_active=True)
        self.target = User.objects.create_user(username='push-target', password='secret', is_active=True)
        self.client.force_login(self.user)
        self.url = reverse('obywatele:toggle_person_push', kwargs={'pk': self.target.pk})

    def test_toggle_mutes_and_unmutes_target(self):
        response = self.client.post(self.url, data='{"enabled": false}', content_type='application/json')
        self.assertEqual(response.json(), {'success': True})
        self.assertTrue(self.user.uzytkownik.muted_push_users.filter(pk=self.target.pk).exists())

        response = self.client.post(self.url, data='{"enabled": true}', content_type='application/json')
        self.assertEqual(response.json(), {'success': True})
        self.assertFalse(self.user.uzytkownik.muted_push_users.filter(pk=self.target.pk).exists())

    def test_cannot_mute_self(self):
        url = reverse('obywatele:toggle_person_push', kwargs={'pk': self.user.pk})
        response = self.client.post(url, data='{"enabled": false}', content_type='application/json')
        self.assertEqual(response.status_code, 400)


class PrivateNoteViewTest(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username='note-author', password='secret', is_active=True)
        self.subject = User.objects.create_user(username='note-subject', password='secret', is_active=True)
        self.client.force_login(self.author)
        self.url = reverse('obywatele:private_note', kwargs={'pk': self.subject.pk})

    def test_create_update_and_delete_note(self):
        detail_url = reverse('obywatele:obywatele_szczegoly', kwargs={'pk': self.subject.pk})
        response = self.client.post(self.url, {'content': 'First note'})
        self.assertRedirects(response, detail_url)
        note = PrivateNote.objects.get(author=self.author.uzytkownik, subject=self.subject.uzytkownik)
        self.assertEqual(note.content, 'First note')

        response = self.client.post(self.url, {'content': '  Updated note  \n  second line '})
        self.assertRedirects(response, detail_url)
        note.refresh_from_db()
        self.assertEqual(note.content, 'Updated note\nsecond line')

        response = self.client.post(self.url, {'content': '  '})
        self.assertRedirects(response, detail_url)
        self.assertFalse(PrivateNote.objects.filter(pk=note.pk).exists())

    def test_note_is_private_and_validates_length_and_self(self):
        response = self.client.post(self.url, {'content': 'x' * 501})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PrivateNote.objects.exists())

        self_url = reverse('obywatele:private_note', kwargs={'pk': self.author.pk})
        response = self.client.post(self_url, {'content': 'Self note'})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PrivateNote.objects.exists())

        other = User.objects.create_user(username='other-note-author', password='secret', is_active=True)
        PrivateNote.objects.create(author=self.author.uzytkownik, subject=self.subject.uzytkownik, content='Only mine')
        self.client.force_login(other)
        detail = self.client.get(reverse('obywatele:obywatele_szczegoly', kwargs={'pk': self.subject.pk}))
        self.assertEqual(detail.context['person_private_note'], None)


class ProfileFormErrorViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='profile-errors', email='old@example.com', password='secret', is_active=True)
        self.client.force_login(self.user)

    def test_profile_edit_routes_require_login(self):
        anonymous_client = Client()
        routes = (
            (reverse('obywatele:change_email'), {'new_email1': 'new@example.com', 'new_email2': 'new@example.com', 'password': 'secret'}),
            (reverse('obywatele:change_username'), {'username': 'new-username'}),
            (reverse('obywatele:upload_avatar'), {'avatar': SimpleUploadedFile('avatar.txt', b'not an image', content_type='text/plain')}),
            (reverse('account_change_password'), {'oldpassword': 'secret', 'password1': 'new-secret', 'password2': 'new-secret'}),
        )

        for url, data in routes:
            with self.subTest(url=url, method='GET'):
                self.assertEqual(anonymous_client.get(url).status_code, 302)
            with self.subTest(url=url, method='POST'):
                self.assertEqual(anonymous_client.post(url, data).status_code, 302)

        toggle_url = f"{reverse('obywatele:toggle_notification')}?type=push_bookkeeping"
        self.assertEqual(anonymous_client.get(toggle_url).status_code, 302)
        self.assertEqual(anonymous_client.post(toggle_url, data=json.dumps({'enabled': True}), content_type='application/json').status_code, 302)

    def test_external_password_change_requires_valid_form(self):
        url = reverse('account_change_password')
        self.assertEqual(self.client.get(url).status_code, 200)

        response = self.client.post(url, {})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('secret'))

    def test_external_password_change_accepts_valid_post(self):
        response = self.client.post(reverse('account_change_password'), {'oldpassword': 'secret', 'password1': 'new-secret', 'password2': 'new-secret'})

        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('new-secret'))

    def test_profile_email_change_form_renders_current_password_field(self):
        response = self.client.get(reverse('obywatele:my_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="password"')

    def test_profile_renders_saved_theme_preference(self):
        profile = self.user.uzytkownik
        profile.theme = Uzytkownik.Theme.DARK
        profile.save(update_fields=['theme'])

        response = self.client.get(reverse('obywatele:my_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-theme-preference="dark"')
        self.assertContains(response, 'data-initial-theme="dark"')
        content = response.content.decode()
        head_start = content.index('<head>')
        head_end = content.index('</head>')
        for element in ('<meta charset=', '<meta name="viewport"', '<link rel="apple-touch-icon"'):
            element_position = content.index(element)
            self.assertLess(head_start, element_position)
            self.assertLess(element_position, head_end)

    def test_theme_toggle_persists_database_value(self):
        url = f"{reverse('obywatele:toggle_notification')}?type=theme"

        response = self.client.post(url, data=json.dumps({'value': 'dark'}), content_type='application/json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.user.uzytkownik.refresh_from_db()
        self.assertEqual(self.user.uzytkownik.theme, Uzytkownik.Theme.DARK)

    def test_finance_push_setting_renders_and_can_be_toggled(self):
        response = self.client.get(reverse('obywatele:my_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(item['type'] == 'push_bookkeeping' for item in response.context['push_notifications']))

        toggle_url = f"{reverse('obywatele:toggle_notification')}?type=push_bookkeeping"
        self.assertEqual(self.client.get(toggle_url).status_code, 405)
        response = self.client.post(toggle_url, data=json.dumps({'enabled': True}), content_type='application/json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.user.uzytkownik.refresh_from_db()
        self.assertTrue(self.user.uzytkownik.push_notifications_bookkeeping)

    def test_notification_toggle_reports_invalid_request(self):
        url = reverse('obywatele:toggle_notification')

        response = self.client.post(f'{url}?type=push_bookkeeping', data='{', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'success': False, 'error': 'Invalid request'})

        response = self.client.post(f'{url}?type=unknown', data=json.dumps({'enabled': True}), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'success': False, 'error': 'Invalid notification type'})

    def test_candidate_email_confirmation_must_match_current_user_email(self):
        profile = self.user.uzytkownik
        EmailAddress.objects.create(user=self.user, email='old@example.com', verified=True, primary=True)
        self.user.email = 'new@example.com'
        self.user.save(update_fields=['email'])

        self.assertFalse(is_email_confirmed_for_candidate(self.user, profile))

    def test_change_email_get_renders_authenticated_form(self):
        response = self.client.get(reverse('obywatele:change_email'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('form', response.context)

    def test_change_email_rerenders_invalid_form(self):
        response = self.client.post(reverse('obywatele:change_email'), {'new_email1': 'new@example.com', 'new_email2': 'different@example.com', 'password': 'secret'})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertContains(response, 'new@example.com')
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'old@example.com')

    def test_change_email_requires_current_password(self):
        response = self.client.post(reverse('obywatele:change_email'), {'new_email1': 'new@example.com', 'new_email2': 'new@example.com', 'password': 'wrong'})

        self.assertEqual(response.status_code, 200)
        self.assertIn('password', response.context['form'].errors)
        self.assertFalse(EmailAddress.objects.filter(user=self.user).exists())

    def test_change_email_waits_for_new_address_confirmation(self):
        response = self.client.post(reverse('obywatele:change_email'), {'new_email1': 'new@example.com', 'new_email2': 'new@example.com', 'password': 'secret'})

        self.assertRedirects(response, reverse('obywatele:my_profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'old@example.com')
        pending_email = EmailAddress.objects.get(user=self.user, email='new@example.com')
        self.assertFalse(pending_email.verified)

        confirmation = EmailConfirmationHMAC.create(pending_email)
        response = self.client.get(reverse('account_confirm_email', kwargs={'key': confirmation.key}))

        self.assertRedirects(response, reverse('obywatele:my_profile'))
        self.user.refresh_from_db()
        pending_email.refresh_from_db()
        self.assertEqual(self.user.email, 'new@example.com')
        self.assertTrue(pending_email.verified)
        self.assertTrue(pending_email.primary)

    def test_change_username_get_renders_authenticated_form(self):
        response = self.client.get(reverse('obywatele:change_username'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('form', response.context)

    def test_change_username_rerenders_invalid_form(self):
        response = self.client.post(reverse('obywatele:change_username'), {'username': ''})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertIn('username', response.context['form'].errors)

    def test_change_username_renders_form_for_authenticated_user(self):
        response = self.client.get(reverse('obywatele:change_username'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].instance, self.user)

    def test_change_username_saves_valid_post(self):
        response = self.client.post(reverse('obywatele:change_username'), {'username': 'renamed-profile-errors'})

        self.assertRedirects(response, reverse('obywatele:my_profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'renamed-profile-errors')

    def test_upload_avatar_reports_invalid_file(self):
        response = self.client.post(reverse('obywatele:upload_avatar'), {'avatar': SimpleUploadedFile('avatar.txt', b'not an image', content_type='text/plain')})

        self.assertRedirects(response, reverse('obywatele:my_profile'))
        self.assertFalse(self.user.uzytkownik.avatar)

    def test_upload_avatar_saves_valid_image(self):
        output = io.BytesIO()
        Image.new('RGB', (32, 32), (10, 20, 30)).save(output, format='PNG')
        avatar = SimpleUploadedFile('avatar.png', output.getvalue(), content_type='image/png')
        upload_url = reverse('obywatele:upload_avatar')

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.assertRedirects(self.client.get(upload_url), reverse('obywatele:my_profile'))
            response = self.client.post(upload_url, {'avatar': avatar})

            self.assertRedirects(response, reverse('obywatele:my_profile'))
            self.assertEqual([message.level for message in get_messages(response.wsgi_request)], [SUCCESS])
            self.user.uzytkownik.refresh_from_db()
            self.assertTrue(self.user.uzytkownik.avatar)
            self.assertTrue(self.user.uzytkownik.avatar.storage.exists(self.user.uzytkownik.avatar.name))

    @override_settings(UPLOAD_IMAGE_MAX_SIZE_MB=1)
    def test_upload_avatar_rejects_file_over_shared_image_limit(self):
        image = Image.effect_noise((1200, 1200), 100).convert('RGB')
        output = io.BytesIO()
        image.save(output, format='PNG')
        avatar = SimpleUploadedFile('large.png', output.getvalue(), content_type='image/png')

        self.assertGreater(avatar.size, 1_000_000)
        response = self.client.post(reverse('obywatele:upload_avatar'), {'avatar': avatar}, follow=True)

        with override('pl'):
            expected_message = _('Image is too large (max %(max_size)s MB).') % {'max_size': 1}
        self.assertContains(response, expected_message)
        self.user.uzytkownik.refresh_from_db()
        self.assertFalse(self.user.uzytkownik.avatar)


class MyProfileDetailsViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='profile-details', password='secret', is_active=True)
        self.profile = self.user.uzytkownik
        self.locality = make_locality('PL', 'Stare miasto')
        self.profile.locality = self.locality
        self.profile.save()
        self.client.force_login(self.user)
        self.url = reverse('obywatele:my_profile')
        self.edit_url = f'{self.url}?edit=details'

    def test_anonymous_user_cannot_edit_profile_details(self):
        client = Client()

        self.assertEqual(client.get(self.edit_url).status_code, 302)
        self.assertEqual(client.post(self.edit_url, profile_post_data()).status_code, 302)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.locality, self.locality)

    def test_get_prefills_profile_details_form(self):
        response = self.client.get(self.edit_url)

        self.assertEqual(response.status_code, 200)
        form = response.context['profile_form']
        self.assertEqual(form.instance.pk, self.profile.pk)
        self.assertEqual(form['locality'].value(), self.locality.pk)
        self.assertEqual(form.fields['locality'].widget.attrs['data-initial-label'], 'Stare miasto')
        self.assertEqual(form['first_name'].value(), self.user.first_name)

    def test_post_updates_profile_and_user_names(self):
        locality = make_locality('PL', 'Gdańsk')
        response = self.client.post(self.edit_url, profile_post_data(locality))

        self.assertRedirects(response, self.url)
        self.profile.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(self.profile.locality, locality)
        self.assertEqual(self.profile.city_display, 'Gdańsk')
        self.assertEqual(self.profile.phone, '+48123456789')
        self.assertEqual(self.user.first_name, 'Jan')
        self.assertEqual(self.user.last_name, 'Kowalski')
        self.assertEqual(Uzytkownik.objects.filter(uid=self.user).count(), 1)

    def test_post_invalid_rerenders_form_without_saving(self):
        data = profile_post_data(locality='', locality_text='')
        response = self.client.post(self.edit_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['profile_form'].errors)
        self.assertContains(response, _('The form could not be saved. Please correct the following errors:'))
        self.assertEqual(response.context['profile_form']['locality'].value(), '')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.locality, self.locality)

    def test_profile_shows_only_a_link_to_resource_list(self):
        Entity.objects.create(entity_type=Entity.Type.RESOURCE, resource_kind=Entity.ResourceKind.GIVE, name='Only-in-finance', author=self.user, assigned_member=self.profile)

        response = self.client.get(self.url)

        self.assertContains(response, f"{reverse('bookkeeping:resource_list')}?add_resource=1#resource-form")
        self.assertNotContains(response, 'Only-in-finance')


class ContactPreferenceFormTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='contact-form', password='secret', is_active=True)
        self.profile = self.user.uzytkownik
        self.client.force_login(self.user)
        self.common = profile_post_data(first_name='Jan', last_name='Kowalski')

    def test_link_contact_does_not_require_phone(self):
        data = {**self.common, 'phone': '', 'preferred_contact_method': 'signal', 'contact_link': 'https://signal.me/#p/example'}

        form = ProfileForm(data=data, instance=self.profile)

        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertEqual(profile.phone, '')
        self.assertEqual(profile.preferred_contact_method, 'signal')

    def test_whatsapp_requires_and_normalizes_phone(self):
        data = {**self.common, 'phone': '501 234 567', 'phone_country': 'PL', 'preferred_contact_method': 'whatsapp', 'contact_link': ''}

        form = ProfileForm(data=data, instance=self.profile)

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['phone'], '+48501234567')
        self.assertEqual(form.cleaned_data['phone_country'], 'PL')

    def test_phone_country_choices_use_full_country_names(self):
        choices = dict(phone_country_choices())

        self.assertEqual(choices['PL'], '+48 — Poland')
        self.assertEqual(choices['AC'], '+247 — Ascension Island')
        self.assertEqual(choices['US'], '+1 — United States')

    def test_existing_phone_is_displayed_without_country_prefix(self):
        self.profile.phone = '+48501234567'
        self.profile.phone_country = 'PL'
        self.profile.save()

        form = ProfileForm(instance=self.profile)

        self.assertEqual(form['phone'].value(), '501 234 567')

    def test_country_is_repaired_from_existing_phone_when_data_is_inconsistent(self):
        self.profile.phone = '+48123123123'
        self.profile.phone_country = 'AC'
        self.profile.save()

        form = ProfileForm(instance=self.profile)

        self.assertEqual(form['phone_country'].value(), 'PL')
        self.assertEqual(form['phone'].value(), '12 312 31 23')

    def test_local_phone_is_normalized_for_selected_country(self):
        data = {**self.common, 'phone': '123123', 'phone_country': 'AC', 'preferred_contact_method': 'phone', 'contact_link': ''}

        form = ProfileForm(data=data, instance=self.profile)

        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertEqual(profile.phone, '+247123123')
        self.assertEqual(profile.phone_country, 'AC')

    def test_signal_accepts_phone_without_profile_link(self):
        data = {**self.common, 'phone': '501 234 567', 'phone_country': 'PL', 'preferred_contact_method': 'signal', 'contact_link': ''}

        form = ProfileForm(data=data, instance=self.profile)

        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertEqual(profile.contact_url, 'https://signal.me/#p/+48501234567')

    def test_business_details_are_saved_when_enabled(self):
        data = {**self.common, 'business_website': 'example.com'}
        form = ProfileForm(data=data, instance=self.profile)

        self.assertEqual(form.fields['business_website'].widget.input_type, 'text')
        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertTrue(profile.business_active)
        self.assertEqual(profile.business_website, 'https://example.com')
        self.assertEqual(profile.business_description, 'Tworzenie oprogramowania')

    def test_business_details_are_cleared_when_disabled(self):
        self.profile.business_active = True
        self.profile.business_website = 'https://example.com'
        self.profile.business_description = 'Old description'
        self.profile.save()
        data = {**self.common, 'business_active': False}

        form = ProfileForm(data=data, instance=self.profile)

        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertFalse(profile.business_active)
        self.assertEqual(profile.business_website, '')
        self.assertEqual(profile.business_description, '')

    def test_profile_location_fields_are_saved_and_country_is_selected_by_iso_code(self):
        locality = make_locality('PL', 'Gdańsk')
        data = {**self.common, 'country': 'PL', 'locality': str(locality.pk), 'locality_text': 'Gdańsk', 'street': 'Długa', 'house_number': '12A', 'apartment_number': '4'}
        form = ProfileForm(data=data, instance=self.profile)

        self.assertTrue(form.is_valid(), form.errors)
        profile = form.save()
        self.assertEqual(profile.country.code, 'PL')
        self.assertEqual(profile.locality, locality)
        self.assertEqual(profile.street, 'Długa')
        self.assertEqual(profile.house_number, '12A')
        self.assertEqual(profile.apartment_number, '4')

    def test_country_catalog_contains_supported_iso_countries(self):
        self.assertTrue(Country.objects.filter(code='US', name='United States').exists())

    def test_new_profile_defaults_to_poland(self):
        self.assertEqual(self.profile.country.code, 'PL')

    def test_profile_and_onboarding_forms_select_stored_country_or_poland(self):
        self.profile.country = Country.objects.get(code='US')
        self.profile.save(update_fields=['country'])
        for form_class in (ProfileForm, OnboardingDetailsForm):
            with self.subTest(form=form_class.__name__):
                form = form_class(instance=self.profile)
                self.assertEqual(form['country'].value(), 'US')
                self.assertIn('value="US" selected', str(form['country']))
                self.profile.country_id = None
                self.assertEqual(form_class(instance=self.profile)['country'].value(), 'PL')
                self.profile.refresh_from_db()

    def test_region_must_belong_to_selected_country(self):
        other_country = Country.objects.exclude(code='PL').first()
        other_region = Region.objects.create(name='Test region', country=other_country)
        data = {**self.common, 'country': 'PL', 'voivodeship': str(other_region.pk)}

        form = ProfileForm(data=data, instance=self.profile)

        self.assertFalse(form.is_valid())
        self.assertIn('voivodeship', form.errors)

    def test_onboarding_form_contains_shared_location_fields(self):
        form = OnboardingDetailsForm(instance=self.profile)

        self.assertIn('country', form.fields)
        self.assertIn('street', form.fields)
        self.assertIn('house_number', form.fields)
        self.assertIn('apartment_number', form.fields)

    def test_view_saves_and_restores_contact_preference(self):
        data = {**self.common, 'phone': '501 234 567', 'phone_country': 'PL', 'preferred_contact_method': 'signal', 'contact_link': ''}

        edit_url = f'{reverse("obywatele:my_profile")}?edit=details'
        response = self.client.post(edit_url, data)

        self.assertEqual(response.status_code, 302)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.preferred_contact_method, 'signal')
        response = self.client.get(edit_url)
        self.assertEqual(response.context['profile_form']['preferred_contact_method'].value(), 'signal')


class DodajViewTest(TestCase):
    """dodaj tworzy kandydata z polami profilu z ONBOARDING_FORM_FIELDS."""

    def setUp(self):
        self.user = User.objects.create_user(username='proposer', password='secret', is_active=True)
        self.client.force_login(self.user)
        self.url = reverse('obywatele:zaproponuj_osobe')

    def test_post_creates_inactive_candidate_with_profile(self):
        boston = make_locality('US', 'Boston')
        data = profile_post_data(boston, country='US', street='Main Street', house_number='8', apartment_number='2', username='kandydat', email='kandydat@example.com')

        with patch('obywatele.views.citizens.citizen_proposed'):
            response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        candidate = User.objects.get(username='kandydat')
        self.assertFalse(candidate.is_active)

        profile = candidate.uzytkownik
        self.assertEqual(profile.polecajacy, 'proposer')
        for field in Uzytkownik.ONBOARDING_FORM_FIELDS:
            if field == 'locality':
                self.assertEqual(profile.locality, boston)
                continue
            expected = '+48123456789' if field == 'phone' else PROFILE_POST_DATA[field]
            self.assertEqual(getattr(profile, field) or '', expected)
        self.assertEqual(profile.country.code, 'US')
        self.assertEqual(profile.street, 'Main Street')
        self.assertEqual(profile.house_number, '8')
        self.assertEqual(profile.apartment_number, '2')

        self.assertTrue(Rate.objects.filter(kandydat=profile, obywatel=self.user.uzytkownik, rate=1).exists())

    def test_post_rejects_duplicate_email(self):
        User.objects.create_user(username='istnieje', email='kandydat@example.com')
        data = profile_post_data(username='kandydat', email='KANDYDAT@example.com')

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(username='kandydat').exists())

    def test_candidate_forms_render_profile_location_fields(self):
        candidate = User.objects.create_user(username='candidate-edit', email='candidate-edit@example.com', is_active=False)

        invite_response = self.client.get(self.url)
        edit_response = self.client.get(reverse('obywatele:candidate_edit', args=[candidate.pk]))

        for response in (invite_response, edit_response):
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'name="country"')
            self.assertContains(response, 'name="street"')
            self.assertContains(response, 'name="house_number"')
            self.assertContains(response, 'name="apartment_number"')


class CitizenPresenceTemplateTest(TestCase):
    def test_citizen_list_renders_presence_colors(self):
        viewer = User.objects.create_user(username='presence-viewer', password='secret', is_active=True)
        green = User.objects.create_user(username='presence-green', is_active=True)
        yellow = User.objects.create_user(username='presence-yellow', is_active=True)
        red = User.objects.create_user(username='presence-red', is_active=True)
        now = django_timezone.now()
        green.uzytkownik.last_presence_at = now
        green.uzytkownik.last_presence_source = 'app'
        green.uzytkownik.save(update_fields=['last_presence_at', 'last_presence_source'])
        yellow.uzytkownik.last_presence_at = now - timedelta(days=1)
        yellow.uzytkownik.last_presence_source = 'push'
        yellow.uzytkownik.save(update_fields=['last_presence_at', 'last_presence_source'])
        red.uzytkownik.last_presence_at = now - timedelta(days=8)
        red.uzytkownik.last_presence_source = 'app'
        red.uzytkownik.save(update_fields=['last_presence_at', 'last_presence_source'])

        self.client.force_login(viewer)
        response = self.client.get(reverse('obywatele:obywatele'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'tw-presence-green')
        self.assertContains(response, 'tw-presence-yellow')
        self.assertContains(response, 'tw-presence-red')

    def test_citizen_list_query_count_does_not_grow_with_users(self):
        viewer = User.objects.create_user(username='query-viewer', password='secret', is_active=True)
        User.objects.create_user(username='query-citizen-1', is_active=True)
        self.client.force_login(viewer)
        with CaptureQueriesContext(connection) as one_user_context:
            self.client.get(reverse('obywatele:obywatele'))

        User.objects.create_user(username='query-citizen-2', is_active=True)
        User.objects.create_user(username='query-citizen-3', is_active=True)
        with CaptureQueriesContext(connection) as three_users_context:
            self.client.get(reverse('obywatele:obywatele'))

        self.assertLessEqual(len(three_users_context), len(one_user_context) + 1)

    def test_dashboard_activity_pulse_uses_presence_recency(self):
        from obywatele.dashboard import get_context

        viewer = User.objects.create_user(username='dashboard-viewer', is_active=True)
        green = User.objects.create_user(username='dashboard-green', is_active=True)
        yellow = User.objects.create_user(username='dashboard-yellow', is_active=True)
        recent = User.objects.create_user(username='dashboard-recent', is_active=True)
        stale = User.objects.create_user(username='dashboard-stale', is_active=True)
        now = django_timezone.now()
        green.uzytkownik.last_presence_at = now
        green.uzytkownik.save(update_fields=['last_presence_at'])
        yellow.uzytkownik.last_presence_at = now - timedelta(days=1)
        yellow.uzytkownik.save(update_fields=['last_presence_at'])
        recent.uzytkownik.last_presence_at = now - timedelta(days=10)
        recent.uzytkownik.save(update_fields=['last_presence_at'])
        stale.uzytkownik.last_presence_at = now - timedelta(days=31)
        stale.uzytkownik.save(update_fields=['last_presence_at'])

        context = get_context(viewer)

        self.assertEqual(context['active_green'], 1)
        self.assertEqual(context['active_yellow'], 1)
        self.assertEqual(context['active_recent'], 1)
        self.assertEqual(context['active_last_month'], 3)
        self.assertEqual(context['inactive'], 2)
        self.assertEqual(context['active_pct'], 60)
        self.assertEqual(context['active_green_end_pct'], 20)
        self.assertEqual(context['active_yellow_end_pct'], 40)
        self.assertEqual(context['active_recent_end_pct'], 60)

        self.client.force_login(viewer)
        response = self.client.get('/')

        self.assertContains(response, '--activity-green-end: 40%;')
        self.assertNotContains(response, 'tw-activity-pulse-bar')


class AccountDeletionFeedbackTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='leaving', password='secret', first_name='Leaving', last_name='Member')
        self.client.force_login(self.user)
        self.url = reverse('obywatele:request_deletion')

    @patch('obywatele.views.profile.publish_deletion_feedback')
    def test_immediate_feedback_is_published_and_not_kept_on_request(self, publish):
        response = self.client.post(self.url, {'reason': 'Brakuje mi spokojniejszej dyskusji.', 'publication_timing': 'now', 'publication_identity': 'named'})

        self.assertEqual(response.status_code, 302)
        publish.assert_called_once_with('Brakuje mi spokojniejszej dyskusji.', anonymous=False, author_name='Leaving Member')
        deletion = DeletionRequest.objects.get(user=self.user)
        self.assertEqual(deletion.reason, '')
        self.assertFalse(deletion.publish_after_deletion)
        self.assertFalse(deletion.publish_anonymously)
        activity = CitizenActivity.objects.get(uzytkownik=self.user.uzytkownik, activity_type=CitizenActivity.ActivityType.DELETION_REQUESTED)
        self.assertEqual(activity.description, '')
        feed_response = self.client.get(reverse('activity'))
        self.assertContains(feed_response, activity.get_activity_type_display())
        self.assertNotContains(feed_response, 'Brakuje mi spokojniejszej dyskusji.')

    @patch('obywatele.views.profile.publish_deletion_feedback')
    def test_delayed_feedback_is_kept_until_deletion(self, publish):
        self.client.post(self.url, {'reason': 'Potrzebuję innego trybu współpracy.', 'publication_timing': 'after_deletion', 'publication_identity': 'anonymous'})

        publish.assert_not_called()
        deletion = DeletionRequest.objects.get(user=self.user)
        self.assertEqual(deletion.reason, 'Potrzebuję innego trybu współpracy.')
        self.assertTrue(deletion.publish_after_deletion)
        self.assertTrue(deletion.publish_anonymously)

    def test_canceling_deletion_removes_delayed_feedback(self):
        self.client.post(self.url, {'reason': 'Jeszcze się zastanowię.', 'publication_timing': 'after_deletion', 'publication_identity': 'anonymous'})

        response = self.client.post(reverse('obywatele:cancel_deletion'))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(DeletionRequest.objects.filter(user=self.user).exists())
        activity = CitizenActivity.objects.get(uzytkownik=self.user.uzytkownik, activity_type=CitizenActivity.ActivityType.DELETION_REQUESTED)
        self.assertContains(self.client.get(reverse('activity')), activity.get_activity_type_display())

    @patch('obywatele.management.commands.count_citizens.citizen_deleted.send')
    @patch('obywatele.management.commands.count_citizens.publish_deletion_feedback')
    def test_delayed_feedback_is_published_after_account_deletion(self, publish, deleted_signal):
        from obywatele.management.commands.count_citizens import Command

        user_id = self.user.id
        DeletionRequest.objects.create(
            user=self.user, scheduled_for=django_timezone.now() - timedelta(days=1), reason='Nie odnajduję się już w tej formule.', publish_after_deletion=True, publish_anonymously=False
        )

        def assert_account_is_gone(*args, **kwargs):
            self.assertFalse(User.objects.filter(pk=user_id).exists())

        publish.side_effect = assert_account_is_gone
        Command().process_deletion_requests()

        deleted_signal.assert_called_once()
        publish.assert_called_once_with('Nie odnajduję się już w tej formule.', anonymous=False, author_name='Leaving Member')
        self.assertFalse(User.objects.filter(pk=user_id).exists())
        self.assertFalse(DeletionRequest.objects.exists())

    @patch('obywatele.management.commands.count_citizens.citizen_deleted.send')
    def test_inactive_cleanup_skips_users_with_deletion_requests(self, deleted_signal):
        from obywatele.management.commands.count_citizens import Command

        self.user.is_active = False
        self.user.last_login = django_timezone.now() - timedelta(days=1)
        self.user.save(update_fields=['is_active', 'last_login'])
        DeletionRequest.objects.create(user=self.user, scheduled_for=django_timezone.now() + timedelta(days=1))

        with patch('site_settings.params.get_param', return_value=0):
            Command().delete_inactive_users()

        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        deleted_signal.assert_not_called()

    @patch('obywatele.management.commands.count_citizens.citizen_deleted.send')
    def test_inactive_deletion_failure_logs_traceback(self, deleted_signal):
        from obywatele.management.commands.count_citizens import Command

        self.user.is_active = False
        self.user.last_login = django_timezone.now() - timedelta(days=1)
        self.user.save(update_fields=['is_active', 'last_login'])

        with (
            patch('site_settings.params.get_param', return_value=0),
            patch.object(Uzytkownik, 'delete', side_effect=RuntimeError('simulated delete failure')),
            self.assertLogs('obywatele.management.commands.count_citizens', level='ERROR') as logs,
        ):
            Command().delete_inactive_users()

        self.assertTrue(any(record.exc_info for record in logs.records))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    @patch('obywatele.management.commands.count_citizens.citizen_deleted.send')
    def test_requested_deletion_failure_logs_traceback(self, deleted_signal):
        from obywatele.management.commands.count_citizens import Command

        DeletionRequest.objects.create(user=self.user, scheduled_for=django_timezone.now() - timedelta(days=1))

        with patch.object(Uzytkownik, 'delete', side_effect=RuntimeError('simulated delete failure')), self.assertLogs('obywatele.management.commands.count_citizens', level='ERROR') as logs:
            Command().process_deletion_requests()

        self.assertTrue(any(record.exc_info for record in logs.records))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_account_deletion_preserves_votes_and_surveys_and_removes_avatar(self):
        from obywatele.management.commands.count_citizens import Command

        other = User.objects.create_user(username='survey-voter', password='secret')
        survey = Survey.objects.create(title='Retained survey', description='', end_date=django_timezone.now(), author=self.user)
        option = SurveyOption.objects.create(survey=survey, text='Yes')
        own_vote = SurveyVote.objects.create(survey=survey, user=self.user, option=option)
        other_vote = SurveyVote.objects.create(survey=survey, user=other, option=option)
        decision = DecyzjaFactory(author=other, status=Decyzja.Status.APPROVED)
        referendum_vote = KtoJuzGlosowal.objects.create(projekt=decision, ktory_uzytkownik_juz_zaglosowal=self.user)
        ballot = VoteCode.objects.create(project=decision, code='anonymous-ballot', vote=True)
        DeletionRequest.objects.create(user=self.user, scheduled_for=django_timezone.now() - timedelta(days=1))

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            profile = self.user.uzytkownik
            profile.avatar.save('account-avatar.png', ContentFile(b'avatar image'), save=True)
            avatar_storage = profile.avatar.storage
            avatar_name = profile.avatar.name
            self.assertTrue(avatar_storage.exists(avatar_name))

            with self.captureOnCommitCallbacks(execute=True):
                Command().process_deletion_requests()

            survey.refresh_from_db()
            own_vote.refresh_from_db()
            other_vote.refresh_from_db()
            referendum_vote.refresh_from_db()
            ballot.refresh_from_db()
            self.assertIsNone(survey.author)
            self.assertEqual(survey.options.count(), 1)
            self.assertEqual(survey.votes.count(), 2)
            self.assertIsNone(own_vote.user)
            self.assertEqual(other_vote.user, other)
            self.assertIsNone(referendum_vote.ktory_uzytkownik_juz_zaglosowal)
            self.assertTrue(ballot.vote)
            self.assertFalse(avatar_storage.exists(avatar_name))

        self.client.force_login(other)
        response = self.client.get(reverse('glosowania:details', kwargs={'pk': decision.pk}))
        self.assertContains(response, 'LM')


@override_settings(EMAIL_SEND_DELAY_SECONDS=0)
class DeletionReminderTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='reminded', email='reminded@example.com', password='secret')

    def make_request(self, **kwargs):
        defaults = {'user': self.user, 'scheduled_for': django_timezone.now() + timedelta(days=2)}
        defaults.update(kwargs)
        return DeletionRequest.objects.create(**defaults)

    def run_reminders(self):
        from obywatele.management.commands.count_citizens import Command

        Command().send_deletion_reminders()

    def language_patch(self):
        return patch('obywatele.management.commands.count_citizens.get_user_language', return_value='en')

    def test_reminder_sent_within_window_with_full_content(self):
        deletion = self.make_request()
        deletion_date = django_timezone.localtime(deletion.scheduled_for).strftime('%Y-%m-%d')

        with self.language_patch():
            self.run_reminders()

        deletion.refresh_from_db()
        self.assertIsNotNone(deletion.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['reminded@example.com'])
        self.assertIn('Your account will be deleted in 3 days', email.subject)
        self.assertIn(deletion_date, email.body)
        self.assertIn('All your data will be permanently removed from the site.', email.body)
        self.assertIn('/obywatele/settings/', email.body)
        self.assertEqual(len(email.alternatives), 1)
        html_body, mimetype = email.alternatives[0]
        self.assertEqual(mimetype, 'text/html')
        self.assertIn(deletion_date, html_body)
        self.assertIn('permanently removed', html_body)
        self.assertIn('href="http', html_body)
        self.assertIn('/obywatele/settings/', html_body)

    def test_reminder_not_sent_before_window(self):
        deletion = self.make_request(scheduled_for=django_timezone.now() + timedelta(days=10))

        with self.language_patch():
            self.run_reminders()

        deletion.refresh_from_db()
        self.assertIsNone(deletion.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 0)

    def test_reminder_sent_exactly_once(self):
        self.make_request()

        with self.language_patch():
            self.run_reminders()
            self.run_reminders()

        self.assertEqual(len(mail.outbox), 1)

    def test_reminder_not_sent_when_overdue(self):
        deletion = self.make_request(scheduled_for=django_timezone.now() - timedelta(hours=1))

        with self.language_patch():
            self.run_reminders()

        deletion.refresh_from_db()
        self.assertIsNone(deletion.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 0)

    def test_reminder_still_sent_when_window_partially_missed(self):
        deletion = self.make_request(scheduled_for=django_timezone.now() + timedelta(days=1))

        with self.language_patch():
            self.run_reminders()

        deletion.refresh_from_db()
        self.assertIsNotNone(deletion.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 1)

    def test_failed_send_is_retried_without_marking(self):
        deletion = self.make_request()

        with self.language_patch(), patch('obywatele.management.commands.count_citizens.citizen_deletion_reminder.send', side_effect=RuntimeError('smtp down')):
            self.run_reminders()

        deletion.refresh_from_db()
        self.assertIsNone(deletion.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 0)

        with self.language_patch():
            self.run_reminders()

        deletion.refresh_from_db()
        self.assertIsNotNone(deletion.reminder_sent_at)
        self.assertEqual(len(mail.outbox), 1)
