from decimal import Decimal, InvalidOperation
import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.core.cache import cache

logger = logging.getLogger(__name__)

PINCODE_CACHE_TTL = 60 * 60 * 24  # 24 hours
GEOCODE_CACHE_TTL = 60 * 60 * 6   # 6 hours
USER_AGENT = 'DesiKartStore/1.0 (contact@desikart.com)'

INDIAN_STATES = (
    'Andhra Pradesh',
    'Arunachal Pradesh',
    'Assam',
    'Bihar',
    'Chhattisgarh',
    'Goa',
    'Gujarat',
    'Haryana',
    'Himachal Pradesh',
    'Jharkhand',
    'Karnataka',
    'Kerala',
    'Madhya Pradesh',
    'Maharashtra',
    'Manipur',
    'Meghalaya',
    'Mizoram',
    'Nagaland',
    'Odisha',
    'Punjab',
    'Rajasthan',
    'Sikkim',
    'Tamil Nadu',
    'Telangana',
    'Tripura',
    'Uttar Pradesh',
    'Uttarakhand',
    'West Bengal',
    'Andaman and Nicobar Islands',
    'Chandigarh',
    'Dadra and Nagar Haveli and Daman and Diu',
    'Delhi',
    'Jammu and Kashmir',
    'Ladakh',
    'Lakshadweep',
    'Puducherry',
)

_FAST_DELIVERY_PREFIXES = ('713', '700', '110', '400', '560', '500', '600', '411', '380')


class LocationServiceError(Exception):
    """Domain error raised when location or pincode lookup fails."""


def normalize_coordinate(raw_value, min_val, max_val):
    """Parse an optional GPS coordinate into a 6-decimal Decimal within [min_val, max_val]."""
    if raw_value is None or str(raw_value).strip() == '':
        return None
    try:
        dec = Decimal(str(raw_value).strip()).quantize(Decimal('0.000001'))
    except (InvalidOperation, ValueError):
        return None
    if dec < Decimal(str(min_val)) or dec > Decimal(str(max_val)):
        return None
    return dec


def estimate_delivery_window(pincode):
    clean = (pincode or '').strip()
    if len(clean) == 6 and clean[:3] in _FAST_DELIVERY_PREFIXES:
        return 'Free Express Delivery in 2–3 days · COD available'
    return 'Free Standard Delivery in 3–5 days · COD available'


def _fetch_json(url, timeout=5):
    req = Request(
        url,
        headers={
            'User-Agent': USER_AGENT,
            'Accept': 'application/json',
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def lookup_indian_pincode(raw_pincode):
    """Resolve a 6-digit Indian pincode into City/District, State, Area & delivery estimate."""
    pincode = (raw_pincode or '').strip()
    if not re.fullmatch(r'[1-9]\d{5}', pincode):
        raise LocationServiceError('Enter a valid 6-digit Indian pincode (e.g. 713301).')

    cache_key = f'store:loc:pin:{pincode}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    url = f'https://api.postalpincode.in/pincode/{pincode}'
    try:
        payload = _fetch_json(url, timeout=5)
    except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
        logger.warning('Pincode API lookup failed for %s: %s', pincode, exc)
        raise LocationServiceError(
            'Pincode auto-lookup is temporarily unreachable — you can enter City & State manually.'
        )

    if not isinstance(payload, list) or not payload:
        raise LocationServiceError(f'No delivery records found for pincode {pincode}.')

    first = payload[0]
    post_offices = first.get('PostOffice') or []
    if first.get('Status') != 'Success' or not post_offices:
        raise LocationServiceError(f'Pincode {pincode} was not found. Please check the 6 digits.')

    primary = post_offices[0]
    district = (primary.get('District') or '').strip()
    block = (primary.get('Block') or '').strip()
    state = (primary.get('State') or '').strip()
    area = (primary.get('Name') or '').strip()

    # Prefer a meaningful city/town over "NA"
    city = district or (block if block.upper() != 'NA' else '') or area
    areas = [po.get('Name', '').strip() for po in post_offices[:6] if po.get('Name')]

    result = {
        'pincode': pincode,
        'city': city,
        'district': district,
        'state': state,
        'area': area,
        'areas': areas,
        'location_label': ', '.join(p for p in (area or city, state) if p),
        'serviceable': True,
        'delivery_estimate': estimate_delivery_window(pincode),
    }
    cache.set(cache_key, result, PINCODE_CACHE_TTL)
    return result


def reverse_geocode_coordinates(raw_lat, raw_lon):
    """Convert browser GPS latitude/longitude into structured Indian address fields."""
    lat = normalize_coordinate(raw_lat, -90, 90)
    lon = normalize_coordinate(raw_lon, -180, 180)
    if lat is None or lon is None:
        raise LocationServiceError('Invalid GPS coordinates supplied.')

    cache_key = f'store:loc:geo:{float(lat):.3f}:{float(lon):.3f}'
    cached = cache.get(cache_key)
    if cached is not None:
        return {**cached, 'latitude': f'{lat:.6f}', 'longitude': f'{lon:.6f}'}

    params = urlencode({
        'format': 'jsonv2',
        'lat': f'{lat:.6f}',
        'lon': f'{lon:.6f}',
        'addressdetails': 1,
        'accept-language': 'en',
    })
    url = f'https://nominatim.openstreetmap.org/reverse?{params}'
    data = None
    try:
        data = _fetch_json(url, timeout=4)
    except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
        logger.warning('Nominatim reverse geocoding failed for (%s, %s): %s', lat, lon, exc)

    # Secondary fallback (BigDataCloud free geocoder) if Nominatim is rate-limited/unreachable
    if not isinstance(data, dict) or data.get('error'):
        bdc_params = urlencode({
            'latitude': f'{lat:.6f}',
            'longitude': f'{lon:.6f}',
            'localityLanguage': 'en',
        })
        bdc_url = f'https://api.bigdatacloud.net/data/reverse-geocode-client?{bdc_params}'
        try:
            bdc = _fetch_json(bdc_url, timeout=4)
            if isinstance(bdc, dict) and (bdc.get('city') or bdc.get('locality') or bdc.get('principalSubdivision')):
                area_b = (bdc.get('locality') or '').strip()
                city_b = (bdc.get('city') or area_b).strip()
                state_b = (bdc.get('principalSubdivision') or '').strip()
                raw_post_b = re.sub(r'\D', '', str(bdc.get('postcode') or ''))
                pincode_b = raw_post_b[:6] if len(raw_post_b) >= 6 else ''
                label_b = ', '.join(p for p in (area_b or city_b, state_b) if p)
                fallback_res = {
                    'latitude': f'{lat:.6f}',
                    'longitude': f'{lon:.6f}',
                    'street_address': area_b,
                    'area': area_b,
                    'locality': area_b,
                    'city': city_b,
                    'state': state_b,
                    'pincode': pincode_b,
                    'location_label': label_b or city_b,
                    'display_name': label_b or city_b,
                    'serviceable': True,
                    'delivery_estimate': estimate_delivery_window(pincode_b),
                }
                cache.set(cache_key, fallback_res, GEOCODE_CACHE_TTL)
                return fallback_res
        except (URLError, HTTPError, TimeoutError, OSError, ValueError) as bdc_exc:
            logger.warning('Secondary reverse geocode failed for (%s, %s): %s', lat, lon, bdc_exc)

        raise LocationServiceError(
            'Could not resolve your GPS coordinates right now. Try entering your 6-digit pincode instead.'
        )

    addr = data.get('address') or {}
    house = (addr.get('house_number') or '').strip()
    building = (addr.get('building') or addr.get('amenity') or '').strip()
    road = (addr.get('road') or addr.get('pedestrian') or '').strip()
    area = (
        addr.get('suburb')
        or addr.get('neighbourhood')
        or addr.get('residential')
        or addr.get('quarter')
        or addr.get('village')
        or ''
    ).strip()
    city = (
        addr.get('city')
        or addr.get('town')
        or addr.get('city_district')
        or addr.get('state_district')
        or addr.get('county')
        or ''
    ).strip()
    # Clean redundant "District" suffix returned by OSM for Indian districts
    city = re.sub(r'\s+district$', '', city, flags=re.IGNORECASE).strip()
    state = (addr.get('state') or '').strip()

    raw_post = re.sub(r'\D', '', str(addr.get('postcode') or ''))
    pincode = raw_post[:6] if len(raw_post) >= 6 else ''

    street_parts = []
    for part in (house, building, road, area):
        if part and part.lower() not in [s.lower() for s in street_parts]:
            street_parts.append(part)
    street_address = ', '.join(street_parts)

    label_parts = []
    for part in (area, city, state):
        if part and part.lower() not in [p.lower() for p in label_parts]:
            label_parts.append(part)
    location_label = ', '.join(label_parts[:2]) or (data.get('display_name') or '')[:120]

    result = {
        'latitude': f'{lat:.6f}',
        'longitude': f'{lon:.6f}',
        'street_address': street_address,
        'area': area,
        'locality': area,
        'city': city,
        'state': state,
        'pincode': pincode,
        'location_label': location_label,
        'display_name': (data.get('display_name') or '').strip(),
        'serviceable': True,
        'delivery_estimate': estimate_delivery_window(pincode),
    }
    cache.set(cache_key, result, GEOCODE_CACHE_TTL)
    return result
