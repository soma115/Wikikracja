"""Testy katalogu miejscowości: normalizacja, import, dopasowanie, endpoint, migracja."""

import json
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.translation import gettext as _

from bookkeeping.models import Partner
from obywatele.localities import alternate_keys, exact_match_localities, import_geonames_data, normalize_key, parse_geonames_row, search_localities
from obywatele.models import Country, Locality, LocalityName
from tests.factories import make_locality

User = get_user_model()


def geonames_row(geonameid, name, *, ascii_name='', alternatenames='', feature_class='P', feature_code='PPL', country='PL', admin1='14', admin2='01', population=1000):
    """One TSV row in the GeoNames dump column layout."""
    columns = [str(geonameid), name, ascii_name or name, alternatenames, '52.0', '21.0', feature_class, feature_code, country, '', admin1, admin2, '', '', str(population), '', '', 'Europe/Warsaw', '2024-01-01']
    return '\t'.join(columns)


class NormalizeKeyTest(TestCase):
    def test_casefolds_strips_diacritics_and_collapses_whitespace(self):
        self.assertEqual(normalize_key('  Łódź  '), 'lodz')
        self.assertEqual(normalize_key('GDAŃSK'), 'gdansk')
        self.assertEqual(normalize_key('Zielona   Góra'), 'zielona gora')
        self.assertEqual(normalize_key('München'), 'munchen')
        self.assertEqual(normalize_key(''), '')
        self.assertEqual(normalize_key(None), '')

    def test_parse_row_rejects_non_populated_features(self):
        row = geonames_row(1, 'Warsaw', feature_class='S', feature_code='RSTN')
        self.assertIsNone(parse_geonames_row(row))
        row = geonames_row(1, 'Warsaw', feature_code='PPLX')
        self.assertIsNone(parse_geonames_row(row))
        self.assertIsNotNone(parse_geonames_row(geonames_row(1, 'Warsaw', feature_code='PPLC')))

    def test_alternate_keys_include_ascii_and_variants_without_duplicates(self):
        row = parse_geonames_row(geonames_row(1, 'Warszawa', ascii_name='Warsaw', alternatenames='Warsaw,Warschau,Varsavia'))
        keys = alternate_keys(row)
        self.assertIn('warsaw', keys)
        self.assertIn('warschau', keys)
        self.assertIn('varsavia', keys)
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn('warszawa', keys)


class LocalityModelTest(TestCase):
    def test_disambiguation_combines_admin2_and_admin1(self):
        locality = make_locality('PL', 'Nowa Wieś', admin1_name='Mazowieckie', admin2_name='garwoliński')
        self.assertEqual(locality.disambiguation, 'garwoliński, Mazowieckie')
        plain = make_locality('PL', 'Warszawa')
        self.assertEqual(plain.disambiguation, '')

    def test_city_display_falls_back_to_legacy_text(self):
        user = User.objects.create_user(username='display-fallback', is_active=True)
        profile = user.uzytkownik
        self.assertEqual(profile.city_display, '')
        profile.city_legacy = 'Nieznanowo'
        self.assertEqual(profile.city_display, 'Nieznanowo')
        locality = make_locality('PL', 'Koluszki')
        profile.locality = locality
        self.assertEqual(profile.city_display, 'Koluszki')

    def test_inactive_locality_stays_linked_and_displayable(self):
        locality = make_locality('PL', 'Stare Miasto', is_active=False)
        user = User.objects.create_user(username='inactive-linked', is_active=True)
        user.uzytkownik.locality = locality
        user.uzytkownik.save(update_fields=['locality'])
        user.uzytkownik.refresh_from_db()
        self.assertEqual(user.uzytkownik.city_display, 'Stare Miasto')


class SearchLocalitiesTest(TestCase):
    def setUp(self):
        self.poland = Country.objects.get(code='PL')
        self.warszawa = make_locality('PL', 'Warszawa', population=1800000)
        self.warszawa.alt_names.add(LocalityName(locality=self.warszawa, key='warsaw'), bulk=False)
        self.small = make_locality('PL', 'Warszawka', population=50)
        self.other_country = make_locality('US', 'Warszawa', population=100)

    def test_canonical_prefix_beats_alternate_exact(self):
        results = search_localities(self.poland, 'warszawa')
        self.assertEqual(results[0].pk, self.warszawa.pk)

    def test_ascii_alternate_is_matched(self):
        results = search_localities(self.poland, 'warsaw')
        self.assertIn(self.warszawa.pk, [locality.pk for locality in results])

    def test_diacritics_and_case_are_folded(self):
        results = search_localities(self.poland, 'WARSZAWA')
        self.assertEqual(results[0].pk, self.warszawa.pk)

    def test_search_is_scoped_to_one_country(self):
        results = search_localities(self.poland, 'warszawa')
        self.assertNotIn(self.other_country.pk, [locality.pk for locality in results])

    def test_short_query_returns_nothing(self):
        self.assertEqual(search_localities(self.poland, 'w'), [])

    def test_inactive_localities_are_excluded(self):
        ghost = make_locality('PL', 'Ghostville', is_active=False)
        results = search_localities(self.poland, 'ghostville')
        self.assertNotIn(ghost.pk, [locality.pk for locality in results])

    def test_prefix_matches_rank_after_exact(self):
        results = search_localities(self.poland, 'warszaw')
        keys = [locality.pk for locality in results]
        self.assertLess(keys.index(self.warszawa.pk), keys.index(self.small.pk))

    def test_population_breaks_ties(self):
        big = make_locality('PL', 'Testowo', population=90000)
        small = make_locality('PL', 'Testowo', population=10)
        results = search_localities(self.poland, 'testowo')
        self.assertLess([locality.pk for locality in results].index(big.pk), [locality.pk for locality in results].index(small.pk))


class ExactMatchTest(TestCase):
    def test_exact_match_uses_canonical_and_alternates(self):
        locality = make_locality('GB', 'London', population=9000000)
        locality.alt_names.add(LocalityName(locality=locality, key='londyn'), bulk=False)
        britain = Country.objects.get(code='GB')
        self.assertEqual([m.pk for m in exact_match_localities(britain, 'London')], [locality.pk])
        self.assertEqual([m.pk for m in exact_match_localities(britain, 'Londyn')], [locality.pk])
        self.assertEqual(list(exact_match_localities(britain, 'Londinium')), [])


class ImportLocalitiesTest(TestCase):
    def _write_dump(self, directory, name, rows):
        path = Path(directory) / name
        path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
        return path

    def test_import_is_idempotent_and_preserves_geonameid_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_dump(tmp, 'cities500.txt', [geonames_row(123, 'Koluszki', population=13000)])
            stats1 = import_geonames_data(tmp)
            stats2 = import_geonames_data(tmp)

        self.assertEqual(stats1['processed'], 1)
        self.assertEqual(stats2['processed'], 1)
        locality = Locality.objects.get(geonameid=123)
        self.assertEqual(locality.name, 'Koluszki')
        self.assertEqual(Locality.objects.filter(geonameid=123).count(), 1)

    def test_import_skips_unknown_countries(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_dump(tmp, 'cities500.txt', [geonames_row(124, 'Nowhere', country='XX')])
            stats = import_geonames_data(tmp)
        self.assertEqual(stats['skipped_country'], 1)
        self.assertFalse(Locality.objects.filter(geonameid=124).exists())

    def test_full_snapshot_deactivates_missing_but_never_deletes(self):
        locality = make_locality('PL', 'Znikowo')
        geonameid = locality.geonameid
        with tempfile.TemporaryDirectory() as tmp:
            self._write_dump(tmp, 'PL.txt', [geonames_row(125, 'Koluszki')])
            import_geonames_data(tmp)
        locality.refresh_from_db()
        self.assertFalse(locality.is_active)
        self.assertTrue(Locality.objects.filter(geonameid=geonameid).exists())

    def test_full_snapshot_reactivates_returning_locality(self):
        locality = make_locality('PL', 'Wracajewo', is_active=False)
        with tempfile.TemporaryDirectory() as tmp:
            self._write_dump(tmp, 'PL.txt', [geonames_row(locality.geonameid, 'Wracajewo')])
            import_geonames_data(tmp)
        locality.refresh_from_db()
        self.assertTrue(locality.is_active)

    def test_cities500_baseline_never_deactivates(self):
        locality = make_locality('PL', 'Baselineowo')
        with tempfile.TemporaryDirectory() as tmp:
            self._write_dump(tmp, 'cities500.txt', [geonames_row(126, 'Inne')])
            import_geonames_data(tmp)
        locality.refresh_from_db()
        self.assertTrue(locality.is_active)

    def test_import_updates_rows_on_conflict(self):
        make_locality('PL', 'Stara Nazwa', geonameid=127)
        with tempfile.TemporaryDirectory() as tmp:
            self._write_dump(tmp, 'cities500.txt', [geonames_row(127, 'Nowa Nazwa')])
            import_geonames_data(tmp)
        self.assertEqual(Locality.objects.get(geonameid=127).name, 'Nowa Nazwa')

    def test_endonyms_replace_canonical_name_and_keep_original_searchable(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'alternatenames').mkdir()
            Path(tmp, 'alternatenames', 'PL.txt').write_text('1\t756135\tpl\tWarszawa\t1\t\t\t\n', encoding='utf-8')
            Path(tmp, 'countryInfo.txt').write_text('PL\tPOL\t616\t65\tpl,en\tWarsaw\tPoland\tPoland\t53\t00\tEurope\thttps://x\tpl\t\t+48\tpl\n', encoding='utf-8')
            Path(tmp, 'admin1CodesASCII.txt').write_text('PL.14\tMazowieckie\tMazowieckie\t1\n', encoding='utf-8')
            self._write_dump(tmp, 'PL.txt', [geonames_row(756135, 'Warsaw', admin1='14')])
            import_geonames_data(tmp)
        locality = Locality.objects.get(geonameid=756135)
        self.assertEqual(locality.name, 'Warszawa')
        keys = set(locality.alt_names.values_list('key', flat=True))
        self.assertIn('warsaw', keys)
        self.assertEqual(locality.admin1_name, 'Mazowieckie')


class LocalitySearchEndpointTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='endpoint-user', password='secret', is_active=True)
        self.url = reverse('obywatele:locality_search')
        self.koluszki = make_locality('PL', 'Koluszki', admin1_name='Łódzkie')

    def test_requires_authentication_or_onboarding_session(self):
        response = Client().get(self.url, {'country': 'PL', 'q': 'kol'})
        self.assertEqual(response.status_code, 403)

    def test_onboarding_session_may_search(self):
        candidate = User.objects.create_user(username='endpoint-candidate', is_active=False)
        client = Client()
        session = client.session
        session['onboarding_user_id'] = candidate.pk
        session.save()
        response = client.get(self.url, {'country': 'PL', 'q': 'kol'})
        self.assertEqual(response.status_code, 200)

    def test_requires_country_and_two_letter_query(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url, {'q': 'kol'}).status_code, 400)
        self.assertEqual(self.client.get(self.url, {'country': 'XX', 'q': 'kol'}).status_code, 400)
        self.assertEqual(self.client.get(self.url, {'country': 'PL', 'q': 'k'}).json(), {'results': []})

    def test_returns_canonical_name_and_admin_context(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url, {'country': 'PL', 'q': 'kolu'})
        data = response.json()
        self.assertEqual(len(data['results']), 1)
        result = data['results'][0]
        self.assertEqual(result['id'], self.koluszki.pk)
        self.assertEqual(result['name'], 'Koluszki')
        self.assertEqual(result['context'], 'Łódzkie')
        self.assertIn('Koluszki', result['label'])


class LocalityFormValidationTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='form-user', password='secret', is_active=True)
        self.profile = self.user.uzytkownik

    def _data(self, locality_value, country='PL', text=''):
        return {
            'first_name': 'A',
            'last_name': 'B',
            'country': country,
            'locality': locality_value,
            'locality_text': text,
            'phone_country': 'PL',
            'phone': '',
            'preferred_contact_method': '',
            'contact_link': '',
            'street': '',
            'house_number': '',
            'apartment_number': '',
            'voivodeship': '',
            'skills_knowledge_hobby': '',
            'want_to_learn': '',
            'job': '',
            'why': '',
        }

    def test_rejects_nonexistent_locality(self):
        from obywatele.forms import ProfileForm

        form = ProfileForm(self._data('99999999', text='x'), instance=self.profile)
        self.assertFalse(form.is_valid())
        self.assertIn('locality', form.errors)

    def test_rejects_inactive_locality(self):
        from obywatele.forms import ProfileForm

        ghost = make_locality('PL', 'Ghost', is_active=False)
        form = ProfileForm(self._data(str(ghost.pk), text='Ghost'), instance=self.profile)
        self.assertFalse(form.is_valid())
        self.assertIn('locality', form.errors)

    def test_rejects_locality_from_another_country(self):
        from obywatele.forms import ProfileForm

        berlin = make_locality('DE', 'Berlin')
        form = ProfileForm(self._data(str(berlin.pk), country='PL', text='Berlin'), instance=self.profile)
        self.assertFalse(form.is_valid())
        self.assertIn(str(_('Select a locality from the selected country.')), str(form.errors['locality']))

    def test_typed_but_unpicked_text_is_not_a_value(self):
        from obywatele.forms import ProfileForm

        form = ProfileForm(self._data('', text='Koluszki'), instance=self.profile)
        self.assertFalse(form.is_valid())
        errors = list(form.errors['locality'])
        self.assertEqual(errors, [str(_('Select a locality from the list.'))])

    def test_valid_pick_is_accepted(self):
        from obywatele.forms import ProfileForm

        locality = make_locality('PL', 'Koluszki')
        form = ProfileForm(self._data(str(locality.pk), text='Koluszki'), instance=self.profile)
        self.assertTrue(form.is_valid(), form.errors)


class MigrateLocalitiesCommandTest(TestCase):
    def _run(self, *args):
        out = StringIO()
        call_command('migrate_localities', *args, stdout=out)
        return out.getvalue()

    def test_unambiguous_exact_match_is_assigned_and_reported(self):
        poland = Country.objects.get(code='PL')
        locality = make_locality('PL', 'Koluszki')
        user = User.objects.create_user(username='migrate-exact', is_active=True)
        user.uzytkownik.city_legacy = 'koluszki'
        user.uzytkownik.country = poland
        user.uzytkownik.save()

        dry = self._run()
        self.assertIn('DRY RUN', dry)
        user.uzytkownik.refresh_from_db()
        self.assertIsNone(user.uzytkownik.locality)

        self._run('--write')
        user.uzytkownik.refresh_from_db()
        self.assertEqual(user.uzytkownik.locality, locality)
        self.assertIsNone(user.uzytkownik.city_legacy)

    def test_country_is_corrected_through_resolution_when_match_lies_elsewhere(self):
        """Cross-country correction is never automatic: it requires an explicit
        resolution entry, which then assigns the locality and corrects country."""
        britain = Country.objects.get(code='GB')
        poland = Country.objects.get(code='PL')
        locality = make_locality('GB', 'London', population=9000000)
        user = User.objects.create_user(username='migrate-correct', is_active=True)
        user.uzytkownik.city_legacy = 'Londyn'
        user.uzytkownik.country = poland
        user.uzytkownik.save()

        # Automatic pass must NOT reach across the border on its own.
        self._run('--write')
        user.uzytkownik.refresh_from_db()
        self.assertIsNone(user.uzytkownik.locality)

        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as handle:
            json.dump({'PL::Londyn': locality.geonameid}, handle)
            path = handle.name
        self._run('--write', '--resolutions', path)
        user.uzytkownik.refresh_from_db()
        self.assertEqual(user.uzytkownik.locality, locality)
        self.assertEqual(user.uzytkownik.country, britain)

    def test_ambiguous_match_is_not_assigned_automatically(self):
        make_locality('PL', 'Duplikat', population=100)
        make_locality('PL', 'Duplikat', population=200)
        user = User.objects.create_user(username='migrate-ambiguous', is_active=True)
        user.uzytkownik.city_legacy = 'Duplikat'
        user.uzytkownik.save()

        report = self._run()
        self.assertIn('Duplikat', report)
        self._run('--write')
        user.uzytkownik.refresh_from_db()
        self.assertIsNone(user.uzytkownik.locality)
        self.assertEqual(user.uzytkownik.city_legacy, 'Duplikat')

    def test_resolution_file_assigns_and_clears(self):
        chosen = make_locality('PL', 'Duplikat2', population=100)
        make_locality('PL', 'Duplikat2', population=200)
        assign_user = User.objects.create_user(username='migrate-res-assign', is_active=True)
        assign_user.uzytkownik.city_legacy = 'Duplikat2'
        assign_user.uzytkownik.save()
        clear_user = User.objects.create_user(username='migrate-res-clear', is_active=True)
        clear_user.uzytkownik.city_legacy = 'Nieistniejące'
        clear_user.uzytkownik.save()

        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as handle:
            json.dump({'PL::Duplikat2': chosen.geonameid, 'PL::Nieistniejące': None}, handle)
            path = handle.name

        self._run('--write', '--resolutions', path)
        assign_user.uzytkownik.refresh_from_db()
        self.assertEqual(assign_user.uzytkownik.locality, chosen)
        clear_user.uzytkownik.refresh_from_db()
        self.assertIsNone(clear_user.uzytkownik.locality)
        self.assertIsNone(clear_user.uzytkownik.city_legacy)

    def test_partner_country_text_is_unified(self):
        partner = Partner.objects.create(name='Legacy Partner', city_legacy='Wrocław', country_legacy='Poland')
        make_locality('PL', 'Wrocław')
        self._run('--write')
        partner.refresh_from_db()
        self.assertEqual(partner.country.code, 'PL')
        self.assertIsNone(partner.country_legacy)
        self.assertEqual(partner.city_display, 'Wrocław')
