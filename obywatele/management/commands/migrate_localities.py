"""Resolve legacy free-text locations into the locality catalog.

Unambiguous exact matches within the record's country are assigned
automatically; everything else is reported with candidates for a manual
decision. Nothing is ever dropped silently: legacy text stays until it is
resolved by an automatic match, a resolution file entry, or a form edit.

Workflow:
1. ``import_localities`` first — matching needs the catalog.
2. ``migrate_localities`` — dry-run report of what would happen.
3. Fill resolutions.json for the reported groups (see docs/LOCALITY_CATALOG.md).
4. ``migrate_localities --write --resolutions resolutions.json``

Resolution keys: ``"CC::city text"`` mapped to a geonameid assign that locality
(and correct the record's country when the locality lies elsewhere); mapped to
null they clear the text as deliberately unresolvable. ``"country::text"``
maps legacy partner country text to an ISO code.
"""

import json
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from bookkeeping.models import Partner
from obywatele.localities import exact_match_localities, normalize_key
from obywatele.map_data import normalize_country
from obywatele.models import Country, Locality, Uzytkownik
from resources.models import Entity


def _legacy_rows():
    """(kind, row, country, city_text) for records with unresolved legacy text."""
    for profile in Uzytkownik.objects.filter(locality__isnull=True).exclude(city_legacy__isnull=True).exclude(city_legacy='').select_related('country'):
        yield 'profile', profile, profile.country, profile.city_legacy
    for partner in Partner.objects.filter(locality__isnull=True).exclude(city_legacy__isnull=True).exclude(city_legacy='').select_related('country'):
        yield 'partner', partner, partner.country, partner.city_legacy
    for entity in Entity.objects.filter(locality__isnull=True).exclude(city_legacy='').select_related('country'):
        yield 'resource', entity, entity.country, entity.city_legacy


def _load_resolutions(path):
    with open(path, encoding='utf-8') as handle:
        raw = json.load(handle)
    if not isinstance(raw, dict):
        raise CommandError('Resolutions file must contain a JSON object.')
    localities = {}
    countries = {}
    for key, value in raw.items():
        if key.startswith('country::'):
            if not isinstance(value, str) or len(value.strip()) != 2:
                raise CommandError(f'Resolution {key!r} must map to a two-letter country code, got {value!r}.')
            countries[normalize_key(key[len('country::') :])] = value.strip().upper()
        elif '::' in key:
            country_code, text = key.split('::', 1)
            if value is not None and not isinstance(value, int):
                raise CommandError(f'Resolution {key!r} must map to a geonameid integer or null, got {value!r}.')
            localities[(country_code.strip().upper(), normalize_key(text))] = value
        else:
            raise CommandError(f'Unrecognized resolution key {key!r}; expected "CC::city text" or "country::text".')
    return localities, countries


class Command(BaseCommand):
    help = 'Assign legacy free-text locations to catalog localities; dry-run unless --write.'

    def add_arguments(self, parser):
        parser.add_argument('--write', action='store_true', help='Apply automatic matches and resolutions (default: dry-run report).')
        parser.add_argument('--resolutions', default='', help='JSON file with manual resolutions, see the command docstring.')

    def _resolve_partner_countries(self, country_resolutions, write):
        """Unify partner legacy country text into Country relations where possible.

        Returns the per-row decided countries so dry-run grouping can simulate
        the resolution that --write would apply first.
        """
        groups = defaultdict(list)
        partners = Partner.objects.filter(country__isnull=True).exclude(country_legacy__isnull=True).exclude(country_legacy='')
        for partner in partners:
            groups[partner.country_legacy.strip()].append(partner)

        decided = {}
        country_rows = list(Country.objects.values_list('code', 'name'))
        countries_by_code = {country.code: country for country in Country.objects.all()}
        for text, rows in sorted(groups.items()):
            code = country_resolutions.get(normalize_key(text)) or normalize_country(text, country_rows)
            country = countries_by_code.get(code or '', None)
            if country is None:
                self.stdout.write(f'  unresolved partner country {text!r} ({len(rows)} rows) — add "country::{text}": "CC" to resolutions')
                continue
            if write:
                for partner in rows:
                    partner.country = country
                    partner.country_legacy = None
                    partner.save(update_fields=('country', 'country_legacy'))
            else:
                for partner in rows:
                    decided[partner.pk] = country
            self.stdout.write(f'  partner country {text!r} → {country.code} ({len(rows)} rows)')
        return decided

    def handle(self, *args, **options):
        write = options['write']
        locality_resolutions = country_resolutions = {}
        if options['resolutions']:
            locality_resolutions, country_resolutions = _load_resolutions(options['resolutions'])
            self.stdout.write(f'Loaded {len(locality_resolutions)} locality and {len(country_resolutions)} country resolutions')
        if not write:
            self.stdout.write('DRY RUN — pass --write to apply changes')

        before = sum(1 for _ in _legacy_rows())
        self.stdout.write(f'Records with unresolved legacy city text: {before}')

        with transaction.atomic():
            decided_countries = self._resolve_partner_countries(country_resolutions, write)

            groups = defaultdict(list)
            for kind, row, country, city_text in _legacy_rows():
                if country is None and kind == 'partner':
                    country = decided_countries.get(row.pk)
                groups[(kind, country.code if country else '', normalize_key(city_text))].append((row, city_text))

            assigned = ambiguous = unmatched = cleared = 0
            reports = []
            for (kind, country_code, key), rows in sorted(groups.items()):
                sample_text = rows[0][1]
                # Rows without a country can only be resolved explicitly through
                # an empty-code key "::text"; the locality then also sets the country.
                resolution = locality_resolutions.get((country_code, key), 'absent')
                if resolution != 'absent':
                    if resolution is None:
                        if write:
                            for row, _text in rows:
                                row.city_legacy = None if kind in ('profile', 'partner') else ''
                                row.save(update_fields=('city_legacy',))
                        cleared += len(rows)
                        reports.append(f'  {kind} {sample_text!r} [{country_code or "??"}] × {len(rows)} — cleared as unresolvable (resolution null)')
                        continue
                    locality = Locality.objects.filter(geonameid=resolution).first()
                    if locality is None:
                        raise CommandError(f'Resolution for {sample_text!r} references unknown geonameid {resolution}.')
                    if write:
                        for row, _text in rows:
                            self._assign(row, kind, locality)
                    assigned += len(rows)
                    note = ' (country corrected)' if country_code and locality.country.code != country_code else ''
                    reports.append(f'  {kind} {sample_text!r} [{country_code or "??"}] × {len(rows)} → {locality.name} [{locality.geonameid}]{note} (resolution)')
                    continue

                if not country_code:
                    unmatched += len(rows)
                    reports.append(f'  {kind} {sample_text!r} [no country] × {len(rows)} — needs resolution "CC::{sample_text}": <geonameid>')
                    continue
                matches = list(exact_match_localities(Country.objects.get(code=country_code), sample_text))
                if len(matches) == 1:
                    locality = matches[0]
                    if write:
                        for row, _text in rows:
                            self._assign(row, kind, locality)
                    assigned += len(rows)
                elif not matches:
                    unmatched += len(rows)
                    reports.append(f'  {kind} {sample_text!r} [{country_code}] × {len(rows)} — no catalog match; resolve or null it')
                else:
                    ambiguous += len(rows)
                    candidates = '; '.join(f'{m.name} ({m.disambiguation or "?"}, pop {m.population}) [{m.geonameid}]' for m in matches[:8])
                    reports.append(f'  {kind} {sample_text!r} [{country_code}] × {len(rows)} — ambiguous: {candidates}')

            if write:
                remaining = sum(1 for _ in _legacy_rows())
                self.stdout.write(f'Assigned: {assigned}, cleared: {cleared}, ambiguous: {ambiguous}, unmatched: {unmatched}')
                self.stdout.write(f'Records with unresolved legacy city text after migration: {remaining}')
            else:
                self.stdout.write(f'Would assign automatically: {assigned}, clear: {cleared}; needs decision: {ambiguous + unmatched} rows in {len(reports)} groups')
            for line in reports:
                self.stdout.write(line)
            if ambiguous or unmatched:
                self.stdout.write('Resolve remaining groups in a resolutions JSON file and re-run with --write --resolutions <file>.')

        if write:
            self.stdout.write(self.style.SUCCESS('Migration applied'))

    def _assign(self, row, kind, locality):
        """Assign the locality, correct the country consistently, clear legacy text."""
        row.locality = locality
        if row.country_id != locality.country_id:
            row.country = locality.country
        if kind == 'partner':
            row.city_legacy = None
            row.country_legacy = None
            row.save(update_fields=('locality', 'country', 'city_legacy', 'country_legacy'))
        elif kind == 'profile':
            row.city_legacy = None
            row.save(update_fields=('locality', 'country', 'city_legacy'))
        else:
            row.city_legacy = ''
            row.save(update_fields=('locality', 'country', 'city_legacy'))
