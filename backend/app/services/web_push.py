"""Account-bound Web Push. Provider requests contain only an event category."""
from __future__ import annotations

import base64
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from urllib.parse import urlsplit

import psycopg
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, EllipticCurvePublicKey
from psycopg.rows import dict_row
from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from app.members import context

logger = logging.getLogger(__name__)
MAX_DEVICES = 6


def _decode(value):
    return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)


def validate_subscription(subscription):
    url = subscription["endpoint"]
    parsed = urlsplit(url)
    host = parsed.netloc
    providers = {
        "fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com",
        "push.services.mozilla.com",
    }
    trusted = host in providers or re.fullmatch(r"[a-z0-9-]+\.(?:push\.apple\.com|notify\.windows\.com)", host)
    if (not trusted or parsed.scheme != "https" or parsed.fragment or len(parsed.path) < 8
            or not re.fullmatch(r"https://[a-z0-9.-]+/[A-Za-z0-9_:.%~/?=&+-]+", url)):
        raise ValueError("Unsupported push service")
    keys = subscription["keys"]
    point = _decode(keys["p256dh"])
    if len(_decode(keys["auth"])) != 16 or len(point) != 65:
        raise ValueError("Invalid subscription")
    EllipticCurvePublicKey.from_encoded_point(SECP256R1(), point)


@lru_cache(maxsize=1)
def _signer():
    return Vapid.from_string(os.environ["WEBPUSH_PRIVATE_KEY"])


def public_key():
    if not os.getenv("WEBPUSH_PRIVATE_KEY"):
        return None
    point = _signer().public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return base64.urlsafe_b64encode(point).decode().rstrip("=")


def _connection():
    if context.enabled:
        return context.registry()
    from app.core_config import get_settings
    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=3)


def _member():
    return context.current.get() if context.enabled else os.getenv("DASHBOARD_OWNER_ID")


def devices():
    uid = _member()
    if not uid or not os.getenv("WEBPUSH_PRIVATE_KEY"):
        return []
    try:
        with _connection() as db:
            return db.execute(
                """SELECT d.id,d.subscription FROM bob.push_devices d JOIN bob.accounts a ON a.id=d.member
                   WHERE d.member=%s AND NOT a.disabled ORDER BY d.created_at DESC LIMIT %s""",
                (uid, MAX_DEVICES),
            ).fetchall()
    except Exception:
        logger.warning("Web Push device registry unavailable")
        return []


class _ProviderSession(requests.Session):
    def post(self, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().post(url, **kwargs)


def _send(device, kind):
    try:
        validate_subscription(device["subscription"])
        with _ProviderSession() as session:
            response = webpush(
                subscription_info=device["subscription"], data=json.dumps({"kind": kind}),
                vapid_private_key=_signer(), vapid_claims={"sub": os.environ["WEBPUSH_SUBJECT"]},
                timeout=4, ttl=300, requests_session=session,
            )
        return response.status_code
    except WebPushException as error:
        return error.response.status_code if error.response is not None else 0
    except Exception:
        # Provider errors can contain the secret subscription URL.
        return 0


def deliver(targets, kind):
    if not targets:
        return False
    uid = _member()
    if not uid:
        return False
    with ThreadPoolExecutor(max_workers=MAX_DEVICES) as pool:
        statuses = list(pool.map(lambda device: _send(device, kind), targets))
    expired = [device["id"] for device, status in zip(targets, statuses) if status in (404, 410)]
    if expired:
        try:
            with _connection() as db:
                db.execute("DELETE FROM bob.push_devices WHERE member=%s AND id=ANY(%s)", (uid, expired))
        except Exception:
            logger.warning("Web Push device cleanup deferred")
    return any(200 <= status < 300 for status in statuses)


def dispatch(targets, kind, pushover=None):
    """Treat an alert as delivered once any enabled transport has accepted it."""
    accepted = []
    if targets:
        try:
            if deliver(targets, kind):
                accepted.append("Web-Push")
        except Exception:
            logger.warning("Web Push delivery unavailable")
    if pushover:
        try:
            result = pushover()
            if int(result.get("status", 0)) == 1:
                accepted.append("Pushover")
        except Exception:
            if not targets:
                raise
            logger.warning("Pushover delivery unavailable")
    return {"status": int(bool(accepted)), "channels": " und ".join(accepted)}
