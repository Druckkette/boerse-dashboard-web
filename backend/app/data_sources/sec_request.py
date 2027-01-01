"""One Redis-backed fair-access gate for SEC requests from all workers."""
import logging
from urllib.parse import urlsplit
import time
from collections.abc import Callable

import requests
from redis import Redis, RedisError

from app.core_config import get_settings
from app.data_sources.provider_guard import retry_seconds
from app.data_sources.provider_usage import record_provider_event


logger = logging.getLogger(__name__)
_RATE_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('PEXPIRE', KEYS[1], 1000) end
return count
"""


def scope_for(url):
    path = urlsplit(url).path.lower()
    if path.endswith(".idx"):
        return "index"
    if path.endswith(".zip"):
        return "archive"
    if "/companyfacts/" in path:
        return "companyfacts"
    if "/files/" in path:
        return "directory"
    return "filings"


class SecRequestError(RuntimeError):
    def __init__(self, message: str, *, reason_code: str = "provider_error", retry_after: int = 0):
        super().__init__(message)
        self.reason_code = reason_code
        self.retry_after = retry_after


def sec_get(
    url: str, *, user_agent: str, timeout: int = 20, stream: bool = False,
    requester: Callable | None = None, headers: dict[str, str] | None = None,
) -> requests.Response:
    if not user_agent.strip():
        raise SecRequestError("SEC_USER_AGENT fehlt.", reason_code="provider_error")
    resource = urlsplit(url)
    target = (resource.hostname or "") + resource.path[:180]
    scope = scope_for(url)
    get = requester or requests.get
    client = Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.3, socket_timeout=0.3)
    try:
        for attempt in range(3):
            try:
                while True:
                    global_pause = client.ttl("provider-backoff:sec")
                    local_pause = client.ttl("provider-backoff:sec:" + scope)
                    cooldown = max(global_pause, local_pause)
                    if cooldown >= 0:
                        raise SecRequestError(f"SEC-Pause für {scope} noch {max(1,cooldown)}s aktiv.",
                            reason_code="rate_limited" if global_pause >= local_pause else "access_denied",
                            retry_after=max(1,cooldown))
                    second = int(time.time())
                    count = client.eval(_RATE_SCRIPT, 1, f"provider-rate:sec:{second}")
                    if count <= 5:
                        break
                    time.sleep(max(0.01, second + 1 - time.time()))
            except RedisError as exc:
                # Fail closed: independent worker-local limits cannot guarantee a global cap.
                raise SecRequestError("Gemeinsamer SEC-Rate-Guard nicht erreichbar.") from exc

            try:
                response = get(url, headers={**(headers or {}), "User-Agent": user_agent.strip(),
                                             "Accept-Encoding": "gzip, deflate"},
                               timeout=timeout, **({"stream": True} if stream else {}))
                record_provider_event("sec_requests")
                record_provider_event("sec_responses")
                if 200 <= response.status_code < 300:
                    record_provider_event("sec_ok")
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
                if attempt < 2:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise SecRequestError(f"SEC-Verbindung: {type(exc).__name__}") from exc
            if response.status_code in {403, 429}:
                status = response.status_code
                record_provider_event(f"sec_{status}_count")
                hint = response.headers.get("Retry-After")
                body = response.content[:8192].lower() if status == 403 else b""
                limited = status == 429 or any(text in body for text in
                    (b"rate threshold", b"rate limit", b"too many requests", b"request rate"))
                shared = limited or bool(hint) or b"undeclared automated" in body
                key = "provider-backoff:sec" + ("" if shared else ":" + scope)
                seconds = retry_seconds(hint, default=900 if shared else 7200)
                response.close()
                try:
                    seconds = max(seconds, client.ttl(key))
                    client.set(key, "1", ex=seconds)
                except RedisError:
                    logger.error("SEC-Pause konnte nicht gespeichert werden")
                logger.warning("SEC HTTP %s für %s, Pause %s %ss", status, target,
                               "global" if shared else scope, seconds)
                raise SecRequestError(f"SEC HTTP {status} für {target}. Abrufpause {seconds}s.",
                                      reason_code="rate_limited" if limited else "access_denied",
                                      retry_after=seconds)
            if 500 <= response.status_code <= 599 and attempt < 2:
                response.close()
                time.sleep(0.5 * (2 ** attempt))
                continue
            return response
        raise SecRequestError("SEC-Abruf fehlgeschlagen.")
    finally:
        client.close()
