import hashlib
import json
import math
import time
import unicodedata
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache

from .map_data import location_key, normalize_city

GEOCODE_SUCCESS_TTL = 30 * 24 * 60 * 60
GEOCODE_FAILURE_TTL = 15 * 60
NOMINATIM_INTERVAL_SECONDS = 1.1
NOMINATIM_LOCK_KEY = 'wikikracja:map-geocode:request-lock'
NOMINATIM_NEXT_REQUEST_KEY = 'wikikracja:map-geocode:next-request'
CACHE_MISS = object()
RATE_LIMITED = object()
STREET_TYPE_PREFIXES = frozenset({'al', 'aleja', 'pl', 'plac', 'ul', 'ulica'})


def geocode_location(location):
    """Resolve a confirmed address, street or city, caching each normalized key."""
    key = location_key(location)
    if key is None:
        return None

    country_code, city, street, house_number = key
    if street and house_number:
        address_result = _cached_search(
            ('address', country_code, city, street, house_number), {'country_code': country_code, 'city': location['city'], 'street': location['street'], 'house_number': location['house_number']}
        )
        if address_result is RATE_LIMITED:
            return None
        if address_result is not None:
            return address_result

        street_result = _cached_search(('street', country_code, city, street), {'country_code': country_code, 'city': location['city'], 'street': location['street']})
        if street_result is RATE_LIMITED:
            return None
        if street_result is not None:
            return street_result

    city_result = _cached_search(('city', country_code, city), {'country_code': country_code, 'city': location['city']})
    return None if city_result is RATE_LIMITED else city_result


def get_cached_coordinates(location):
    """Read known results without causing a request to the geocoder."""
    key = location_key(location)
    if key is None:
        return None

    country_code, city, street, house_number = key
    if street and house_number:
        address_coordinates = _coordinates_from_cache(('address', country_code, city, street, house_number))
        if address_coordinates is not None:
            return address_coordinates
        street_coordinates = _coordinates_from_cache(('street', country_code, city, street))
        if street_coordinates is not None:
            return street_coordinates
    return _coordinates_from_cache(('city', country_code, city))


def _coordinates_from_cache(key_parts):
    try:
        value = cache.get(_cache_key(key_parts), CACHE_MISS)
    except Exception:
        return None
    return None if value is CACHE_MISS else value


def _cached_search(key_parts, location):
    cache_key = _cache_key(key_parts)
    try:
        cached_result = cache.get(cache_key, CACHE_MISS)
    except Exception:
        return None
    if cached_result is not CACHE_MISS:
        return cached_result

    results = _search_nominatim(location)
    if results is RATE_LIMITED:
        return RATE_LIMITED
    coordinates = _select_result(results, location)
    try:
        cache.set(cache_key, coordinates, GEOCODE_SUCCESS_TTL if coordinates else GEOCODE_FAILURE_TTL)
    except Exception:
        return None
    return coordinates


def _search_nominatim(location):
    endpoint = getattr(settings, 'MAP_GEOCODER_URL', 'https://nominatim.openstreetmap.org/search')
    user_agent = getattr(settings, 'MAP_GEOCODER_USER_AGENT', '')
    parsed_endpoint = urlsplit(endpoint)
    if parsed_endpoint.scheme != 'https' or not parsed_endpoint.netloc or not user_agent:
        return []

    query = {'format': 'jsonv2', 'addressdetails': 1, 'limit': 5, 'countrycodes': location['country_code'].lower(), 'city': location['city']}
    if location.get('street'):
        query['street'] = f"{location['house_number']} {location['street']}" if location.get('house_number') else location['street']

    if not _wait_for_nominatim_slot():
        return RATE_LIMITED

    request = Request(f'{endpoint}?{urlencode(query)}', headers={'User-Agent': user_agent, 'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        return []
    return payload if isinstance(payload, list) else []


def _select_result(results, location):
    exact_address_matches = []
    street_matches = []
    exact_city_matches = []
    partial_city_matches = []
    city_centers = []
    for result in results:
        if not isinstance(result, dict):
            continue
        address = result.get('address') or {}
        if not isinstance(address, dict) or _normalize_geocoder_text(address.get('country_code')) != location['country_code'].casefold():
            continue
        city_level = _city_match_level(result, address, location['city'])
        if city_level is None:
            continue

        coordinates = _coordinates_from_result(result)
        if coordinates is None:
            continue
        if city_level == 'exact':
            exact_city_matches.append(coordinates)
            if result.get('class') == 'place' and result.get('type') in {'city', 'town', 'village', 'municipality', 'hamlet'}:
                city_centers.append(coordinates)
        else:
            partial_city_matches.append(coordinates)

        if location.get('street') and _result_matches_street(address, location['street']):
            street_matches.append(coordinates)
            if location.get('house_number') and _result_matches_address(address, location['street'], location['house_number']):
                exact_address_matches.append(coordinates)

    if location.get('street'):
        if location.get('house_number'):
            confirmed = set(exact_address_matches)
            return next(iter(confirmed)) if len(confirmed) == 1 else None
        return street_matches[0] if street_matches else None
    if city_centers:
        return city_centers[0]
    if exact_city_matches:
        return exact_city_matches[0]
    if partial_city_matches:
        return partial_city_matches[0]
    return None


def _city_match_level(result, address, city):
    """Classify how well a geocoder result matches the entered city name.

    'exact' means the same name; 'partial' means the result name contains all
    city tokens (e.g. 'Greater London' for 'London'), which is precise enough
    for an approximate map marker.
    """
    expected_tokens = _name_tokens(city)
    if not expected_tokens:
        return None
    values = [address.get(key, '') for key in ('city', 'town', 'village', 'municipality', 'hamlet')]
    values.append(result.get('name', ''))
    level = None
    for value in values:
        if not isinstance(value, str):
            continue
        tokens = _name_tokens(value)
        if tokens == expected_tokens:
            return 'exact'
        if expected_tokens < tokens:
            level = 'partial'
    return level


def _name_tokens(value):
    normalized = unicodedata.normalize('NFKD', (value or '').casefold())
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return set(''.join(char if char.isalnum() else ' ' for char in normalized).split())


def _result_matches_street(address, street):
    street_fields = ('road', 'residential', 'pedestrian', 'footway', 'path')
    expected_street = _normalize_street_name(street)
    return any(_normalize_street_name(address.get(field)) == expected_street for field in street_fields if address.get(field))


def _result_matches_address(address, street, house_number):
    return _result_matches_street(address, street) and _normalize_geocoder_text(address.get('house_number')) == normalize_city(house_number)


def _normalize_street_name(value):
    if not isinstance(value, str):
        return ''
    normalized = unicodedata.normalize('NFKD', value.casefold())
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    parts = ''.join(char if char.isalnum() else ' ' for char in normalized).split()
    if parts and parts[0] in STREET_TYPE_PREFIXES:
        parts = parts[1:]
    return ' '.join(parts)


def _normalize_geocoder_text(value):
    return value.strip().casefold() if isinstance(value, str) else ''


def _coordinates_from_result(result):
    try:
        latitude = float(result['lat'])
        longitude = float(result['lon'])
    except (KeyError, TypeError, ValueError):
        return None
    if math.isfinite(latitude) and math.isfinite(longitude) and -90 <= latitude <= 90 and -180 <= longitude <= 180:
        return latitude, longitude
    return None


def _cache_key(parts):
    digest = hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()
    return f'wikikracja:map-geocode:v1:{digest}'


def _wait_for_nominatim_slot():
    token = uuid.uuid4().hex
    lock_deadline = time.monotonic() + 10
    while time.monotonic() < lock_deadline:
        try:
            acquired = cache.add(NOMINATIM_LOCK_KEY, token, timeout=5)
        except Exception:
            return False
        if not acquired:
            time.sleep(0.05)
            continue

        try:
            next_allowed = cache.get(NOMINATIM_NEXT_REQUEST_KEY, 0)
            wait_seconds = next_allowed - time.time()
            if wait_seconds <= 0:
                cache.set(NOMINATIM_NEXT_REQUEST_KEY, time.time() + NOMINATIM_INTERVAL_SECONDS, timeout=60)
                return True
        except Exception:
            return False
        finally:
            try:
                if cache.get(NOMINATIM_LOCK_KEY) == token:
                    cache.delete(NOMINATIM_LOCK_KEY)
            except Exception:
                pass

        time.sleep(min(wait_seconds, 0.25))
    return False
