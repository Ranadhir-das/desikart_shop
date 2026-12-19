import hashlib
import time

from django.core.cache import cache


def get_client_ip(request):
    forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').strip()
    if forwarded:
        return forwarded.split(',')[0].strip()
    return (request.META.get('REMOTE_ADDR') or 'unknown').strip()


def _rate_key(scope, identifier):
    digest = hashlib.sha256(f'{scope}:{identifier}'.encode('utf-8')).hexdigest()[:32]
    return f'store:rl:{scope}:{digest}'


def check_rate_limit(scope, identifier, limit, window_seconds):
    """
    Check whether `identifier` under `scope` is still below `limit` within `window_seconds`.
    Returns (allowed: bool, retry_after_seconds: int).
    """
    key = _rate_key(scope, identifier)
    record = cache.get(key)
    now = time.time()
    if not record or record.get('reset_at', 0) <= now:
        return True, 0
    if int(record.get('count', 0)) >= limit:
        retry_after = max(1, int(record['reset_at'] - now) + 1)
        return False, retry_after
    return True, 0


def record_rate_limit_hit(scope, identifier, window_seconds):
    """Increment rate-limit counter for `identifier` under `scope`."""
    key = _rate_key(scope, identifier)
    now = time.time()
    record = cache.get(key)
    if not record or record.get('reset_at', 0) <= now:
        record = {'count': 1, 'reset_at': now + window_seconds}
        ttl = window_seconds
    else:
        record = {'count': int(record['count']) + 1, 'reset_at': record['reset_at']}
        ttl = max(1, int(record['reset_at'] - now) + 1)
    cache.set(key, record, ttl)
    return record['count']


def reset_rate_limit(scope, identifier):
    cache.delete(_rate_key(scope, identifier))
