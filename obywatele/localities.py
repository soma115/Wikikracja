"""Locality catalog normalization, GeoNames parsing and matching helpers.

The catalog identifies populated places consistently. It is not used for
geocoding and never queries an external provider while serving forms.
"""

import unicodedata

SELECTABLE_FEATURE_CODES = frozenset({'PPL', 'PPLA', 'PPLA2', 'PPLA3', 'PPLA4', 'PPLC', 'PPLF', 'PPLG', 'PPLL', 'PPLR', 'PPLS'})

# GeoNames dump columns (tab separated, no header row).
COL_GEONAMEID = 0
COL_NAME = 1
COL_ASCIINAME = 2
COL_ALTERNATENAMES = 3
COL_FEATURE_CLASS = 6
COL_FEATURE_CODE = 7
COL_COUNTRY_CODE = 8
COL_ADMIN1 = 10
COL_ADMIN2 = 11
COL_POPULATION = 14

MAX_KEY_LENGTH = 200


# Letters without an NFKD canonical decomposition that ASCII-fold for matching.
# Keys are casefolded forms; casefolding happens before translation.
EXTRA_FOLDING = str.maketrans({'ł': 'l', 'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'đ': 'd', 'ð': 'd', 'þ': 'th', 'ı': 'i', 'ŋ': 'n', 'ħ': 'h', 'ə': 'a'})


def normalize_key(value):
    """Casefolded, diacritic-free, whitespace-collapsed key for matching.

    NFKD strips combining marks but cannot fold letters like ł or ø that have
    no canonical decomposition; those are transliterated explicitly first so
    that users typing without diacritics still match (Lodz → Łódź).
    """
    folded = (value or '').casefold().translate(EXTRA_FOLDING)
    decomposed = unicodedata.normalize('NFKD', folded)
    stripped = ''.join(char for char in decomposed if not unicodedata.combining(char))
    return ' '.join(stripped.split())[:MAX_KEY_LENGTH]


def parse_geonames_row(line):
    """Parse one GeoNames dump row; return None for non-selectable features."""
    parts = line.rstrip('\n').split('\t')
    if len(parts) < 15:
        return None
    if parts[COL_FEATURE_CLASS] != 'P' or parts[COL_FEATURE_CODE] not in SELECTABLE_FEATURE_CODES:
        return None
    try:
        geonameid = int(parts[COL_GEONAMEID])
        population = int(parts[COL_POPULATION] or 0)
    except ValueError:
        return None
    return {
        'geonameid': geonameid,
        'name': parts[COL_NAME][:MAX_KEY_LENGTH],
        'ascii_name': parts[COL_ASCIINAME][:MAX_KEY_LENGTH],
        'alternatenames': parts[COL_ALTERNATENAMES],
        'feature_code': parts[COL_FEATURE_CODE],
        'country_code': parts[COL_COUNTRY_CODE].upper(),
        'admin1_code': parts[COL_ADMIN1][:20],
        'admin2_code': parts[COL_ADMIN2][:20],
        'population': max(population, 0),
    }


def alternate_keys(row):
    """Normalized alternate keys for a parsed row, deduplicated.

    The ASCII/romanized name is always a candidate so that non-Latin names
    remain searchable in Latin keyboards. Keys are deliberately not capped:
    dropping tail variants silently breaks legitimate cross-language matching.
    """
    keys = []
    seen = set()
    canonical = normalize_key(row['name'])

    def add(value):
        key = normalize_key(value)
        if len(key) < 2 or key == canonical or key in seen:
            return
        seen.add(key)
        keys.append(key)

    add(row['ascii_name'])
    for alternate in row['alternatenames'].split(','):
        add(alternate)
    return keys


def exact_match_localities(country, city_text):
    """Active localities in the country exactly matching the text or an alternate."""
    from obywatele.models import Locality

    key = normalize_key(city_text)
    if not key:
        return Locality.objects.none()
    canonical = Locality.objects.filter(country=country, is_active=True, search_key=key)
    alternates = Locality.objects.filter(country=country, is_active=True, alt_names__key=key)
    return (canonical | alternates).distinct().order_by('-population', 'name', 'pk')


def search_localities(country, query, limit=20):
    """Ranked active localities of one country for the autocomplete picker.

    Exact canonical matches rank before exact alternates, then prefix matches
    of both kinds; ties break by population so prominent places surface first.
    """
    from obywatele.models import Locality

    key = normalize_key(query)
    if len(key) < 2 or country is None:
        return []

    base = Locality.objects.filter(country=country, is_active=True)
    fields = ('name', 'population', 'admin1_name', 'admin2_name')
    # Rank tiers in priority order; a locality keeps the best tier it reaches.
    tiers = (
        (0, base.filter(search_key=key)),
        (1, base.filter(alt_names__key=key)),
        (2, base.filter(search_key__startswith=key).exclude(search_key=key)),
        (3, base.filter(alt_names__key__startswith=key).exclude(alt_names__key=key)),
    )
    best = {}
    for tier, queryset in tiers:
        for locality in queryset.only(*fields)[: limit * 4]:
            if locality.pk not in best or tier < best[locality.pk][0]:
                best[locality.pk] = (tier, locality)

    ordered = sorted(best.values(), key=lambda item: (item[0], -item[1].population, item[1].name, item[1].pk))
    return [locality for _tier, locality in ordered[:limit]]


def load_admin_names(data_dir):
    """Admin division names keyed by the codes used inside country rows.

    Rows carry bare admin1/admin2 codes; the files key them as
    ``CC.admin1`` and ``CC.admin1.admin2``.
    """
    from pathlib import Path

    admin1 = {}
    admin2 = {}
    admin1_path = Path(data_dir) / 'admin1CodesASCII.txt'
    admin2_path = Path(data_dir) / 'admin2Codes.txt'
    if admin1_path.exists():
        for line in admin1_path.read_text(encoding='utf-8').splitlines():
            parts = line.split('\t')
            if len(parts) >= 2:
                admin1[parts[0]] = parts[1][:200]
    if admin2_path.exists():
        for line in admin2_path.read_text(encoding='utf-8').splitlines():
            parts = line.split('\t')
            if len(parts) >= 2:
                admin2[parts[0]] = parts[1][:200]
    return admin1, admin2


def load_country_languages(data_dir):
    """Dominant (first-listed) ISO language per country from countryInfo.txt."""
    from pathlib import Path

    languages = {}
    path = Path(data_dir) / 'countryInfo.txt'
    if not path.exists():
        return languages
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) > 15 and parts[0] and parts[15]:
            languages[parts[0].upper()] = parts[15].split(',')[0].strip().lower()
    return languages


def load_endonym_names(data_dir, country_code, language):
    """Preferred local-language names for a full-import country.

    GeoNames uses international exonyms as canonical names for some prominent
    cities ("Warsaw", not "Warszawa"). The per-country alternate names file
    flags the preferred name in the country's language, which is what people
    actually use and expect to see. Rows missing the file keep canonical names.
    """
    from pathlib import Path

    path = Path(data_dir) / 'alternatenames' / f'{country_code}.txt'
    if not language or not path.exists():
        return {}
    endonyms = {}
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            parts = line.rstrip('\n').split('\t')
            if len(parts) < 8 or parts[2] != language or parts[4] != '1' or parts[6] or parts[7]:
                continue
            try:
                geonameid = int(parts[1])
            except ValueError:
                continue
            endonyms.setdefault(geonameid, parts[3][:MAX_KEY_LENGTH])
    return endonyms


def _prepare_row(row, admin1_names, admin2_names, endonyms=None):
    """Derive the stored fields of one parsed row."""
    row = dict(row)
    if endonyms:
        endonym = endonyms.get(row['geonameid'])
        if endonym and normalize_key(endonym) != normalize_key(row['name']):
            # The original canonical name stays searchable as an alternate.
            row['alternatenames'] = f"{row['name']},{row['alternatenames']}" if row['alternatenames'] else row['name']
            row['name'] = endonym
    row['search_key'] = normalize_key(row['name'])
    row['admin1_name'] = admin1_names.get(f"{row['country_code']}.{row['admin1_code']}", '') if row['admin1_code'] else ''
    row['admin2_name'] = admin2_names.get(f"{row['country_code']}.{row['admin1_code']}.{row['admin2_code']}", '') if row['admin1_code'] and row['admin2_code'] else ''
    row['alt_keys'] = alternate_keys(row)
    return row


def _upsert_batch(rows, countries_by_code):
    """Upsert one batch of prepared rows keyed by geonameid; refresh alternates."""
    from obywatele.models import Locality, LocalityName

    objects = [
        Locality(
            geonameid=row['geonameid'],
            country=countries_by_code[row['country_code']],
            name=row['name'],
            search_key=row['search_key'],
            feature_code=row['feature_code'],
            population=row['population'],
            admin1_code=row['admin1_code'],
            admin2_code=row['admin2_code'],
            admin1_name=row['admin1_name'],
            admin2_name=row['admin2_name'],
            is_active=True,
        )
        for row in rows
    ]
    Locality.objects.bulk_create(
        objects,
        batch_size=500,
        update_conflicts=True,
        update_fields=('country', 'name', 'search_key', 'feature_code', 'population', 'admin1_code', 'admin2_code', 'admin1_name', 'admin2_name', 'is_active'),
        unique_fields=('geonameid',),
    )

    pk_by_geonameid = {}
    wanted = {}
    geonameids = [row['geonameid'] for row in rows]
    for start in range(0, len(geonameids), 500):
        chunk = geonameids[start : start + 500]
        for pk, geonameid in Locality.objects.filter(geonameid__in=chunk).values_list('pk', 'geonameid'):
            pk_by_geonameid[geonameid] = pk
    for row in rows:
        pk = pk_by_geonameid.get(row['geonameid'])
        if pk:
            wanted[pk] = set(row['alt_keys'])

    existing = {}
    pks = list(wanted)
    for start in range(0, len(pks), 500):
        chunk = pks[start : start + 500]
        for locality_id, key in LocalityName.objects.filter(locality_id__in=chunk).values_list('locality_id', 'key'):
            existing.setdefault(locality_id, set()).add(key)

    to_create = []
    to_delete = []
    for locality_id, keys in wanted.items():
        current = existing.get(locality_id, set())
        to_create.extend(LocalityName(locality_id=locality_id, key=key) for key in keys - current)
        to_delete.extend((locality_id, key) for key in current - keys)
    if to_create:
        LocalityName.objects.bulk_create(to_create, batch_size=1000, ignore_conflicts=True)
    removals = {}
    for locality_id, key in to_delete:
        removals.setdefault(locality_id, []).append(key)
    for locality_id, keys in removals.items():
        LocalityName.objects.filter(locality_id=locality_id, key__in=keys).delete()


def import_geonames_data(data_dir, *, log=lambda message: None):
    """Import every catalog file found in the directory, idempotently.

    ``cities500.txt`` is the additive worldwide baseline: it never deactivates
    rows. Every two-letter ``CC.txt`` file is a full country snapshot: rows of
    that country missing from it become inactive (never deleted, so existing
    references stay valid) and reappear when the snapshot contains them again.
    """
    import time
    from pathlib import Path

    from obywatele.models import Country, Locality

    data_dir = Path(data_dir)
    countries_by_code = {country.code: country for country in Country.objects.all()}
    admin1_names, admin2_names = load_admin_names(data_dir)
    country_languages = load_country_languages(data_dir)
    started = time.monotonic()
    stats = {'processed': 0, 'skipped_country': 0, 'skipped_feature': 0, 'deactivated': 0, 'endonyms': 0}

    full_files = sorted(path for path in data_dir.glob('??.txt'))
    sources = []
    baseline = data_dir / 'cities500.txt'
    if baseline.exists():
        sources.append((baseline, False))
    sources.extend((path, True) for path in full_files)

    seen_in_full = {}
    for path, is_full in sources:
        endonyms = {}
        if is_full:
            country_code = path.stem.upper()
            endonyms = load_endonym_names(data_dir, country_code, country_languages.get(country_code, ''))
            if endonyms:
                log(f'{country_code}: {len(endonyms)} preferred local names loaded')
        batch = []
        with open(path, encoding='utf-8') as handle:
            for line in handle:
                row = parse_geonames_row(line)
                if row is None:
                    stats['skipped_feature'] += 1
                    continue
                if row['country_code'] not in countries_by_code:
                    stats['skipped_country'] += 1
                    continue
                stats['processed'] += 1
                if is_full and row['country_code'] == path.stem.upper():
                    seen_in_full.setdefault(row['country_code'], set()).add(row['geonameid'])
                prepared = _prepare_row(row, admin1_names, admin2_names, endonyms)
                if endonyms.get(row['geonameid']) and prepared['name'] != row['name']:
                    stats['endonyms'] += 1
                batch.append(prepared)
                if len(batch) >= 2000:
                    _upsert_batch(batch, countries_by_code)
                    batch = []
        if batch:
            _upsert_batch(batch, countries_by_code)
        log(f'{path.name}: imported')

    for country_code, geonameids in sorted(seen_in_full.items()):
        country = countries_by_code.get(country_code)
        if country is None:
            continue
        # A full snapshot can hold tens of thousands of ids, beyond SQLite's
        # variable limit, so membership is tested in Python instead of a huge IN.
        stale = [pk for pk, geonameid in Locality.objects.filter(country=country, is_active=True).values_list('pk', 'geonameid') if geonameid not in geonameids]
        for start in range(0, len(stale), 500):
            Locality.objects.filter(pk__in=stale[start : start + 500]).update(is_active=False)
        stats['deactivated'] += len(stale)
        log(f'{country_code}: {len(stale)} localities deactivated as missing from the full snapshot')

    stats['seconds'] = round(time.monotonic() - started, 1)
    stats['total'] = Locality.objects.count()
    return stats
