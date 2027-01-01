"""Best-effort provider counters, shared by workers and attached to job results."""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from redis import Redis, RedisError

from app.core_config import get_settings


METRICS = (
    "sec_requests", "sec_bulk_downloads", "sec_429_count", "yahoo_requests",
    "fmp_requests", "fmp_429_count", "cache_hits", "fallback_used",
    "avoided_sec_requests", "avoided_yahoo_fallbacks", "avoided_fmp_fallbacks",
    "instrument_type_skipped", "sec_403_count", "fmp_402_count", "fmp_plan_skips",
    "sec_responses", "sec_ok", "fmp_responses", "fmp_ok", "yahoo_batches", "yahoo_nonempty",
    "alpha_measured", "alpha_valid_count", "alpha_supplement_count", "alpaca_requests", "alpaca_valid_count",
    "alpha_requests", "alpha_429_count", "alpha_access_count", "alpha_invalid_count",
)
_current: ContextVar[Counter | None] = ContextVar("provider_usage", default=None)


@contextmanager
def capture_provider_usage():
    counts: Counter = Counter()
    token = _current.set(counts)
    try:
        yield counts
    finally:
        _current.reset(token)


def record_provider_event(metric: str, amount: int = 1) -> None:
    if metric not in METRICS or amount <= 0:
        return
    counts = _current.get()
    if counts is not None:
        counts[metric] += amount
    day = datetime.now(UTC).strftime("%Y%m%d")
    try:
        client = Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.2, socket_timeout=0.2)
        try:
            pipe = client.pipeline()
            pipe.incrby(f"provider-usage:{day}:{metric}", amount)
            pipe.expire(f"provider-usage:{day}:{metric}", 8 * 86400)
            pipe.execute()
        finally:
            client.close()
    except RedisError:
        pass


def usage_today() -> dict[str, int]:
    day = datetime.now(UTC).strftime("%Y%m%d")
    try:
        client = Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.2, socket_timeout=0.2)
        try:
            values = client.mget([f"provider-usage:{day}:{metric}" for metric in METRICS])
        finally:
            client.close()
        return {metric: int(value or 0) for metric, value in zip(METRICS, values)}
    except RedisError:
        return {metric: 0 for metric in METRICS}


def current_provider_usage() -> dict[str, int]:
    return dict(_current.get() or {})


def reserve_call(client, provider, limit):
    """Count outbound attempts atomically, across all processes (UTC day)."""
    metric = provider + "_requests"
    key = f"provider-usage:{datetime.now(UTC):%Y%m%d}:{metric}"
    allowed = client.eval("""
        if tonumber(redis.call('GET',KEYS[1]) or 0) >= tonumber(ARGV[1]) then return 0 end
        redis.call('INCR',KEYS[1])
        redis.call('EXPIRE',KEYS[1],691200)
        return 1
    """, 1, key, limit)
    if allowed and _current.get() is not None:
        _current.get()[metric] += 1
    return bool(allowed)
