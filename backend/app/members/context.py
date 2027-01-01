"""Member-only connections. No connection to a default workspace, even in a worker."""

from contextvars import ContextVar
from functools import lru_cache
import hashlib
import hmac
import os
import re

import psycopg
from psycopg.rows import dict_row

current = ContextVar("member", default="")
enabled = os.environ.get("APP_MEMBERS") == "1"
cookie = "__Host-bob-session"


@lru_cache(maxsize=3)
def writable(model):
    """The ORM reads the combined view. Bulk writes only target the personal table."""
    if not enabled:
        return model.__table__
    from sqlalchemy import MetaData

    return model.__table__.to_metadata(MetaData(), name="own_" + model.__tablename__)


def registry():
    return psycopg.connect(os.environ["MEMBER_DSN"], row_factory=dict_row, connect_timeout=5)


def secret(uid):
    if not re.fullmatch("[0-9a-f]{32}", uid):
        raise RuntimeError("Missing account")
    return hmac.new(os.environ["MEMBER_SEED"].encode(), uid.encode(), hashlib.sha256).hexdigest()


def connect():
    uid = current.get()
    return psycopg.connect(
        os.environ["MEMBER_DSN"], user="bob_u_" + uid, password=secret(uid), connect_timeout=6
    )


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def audit(db, uid, action):
    db.execute("INSERT INTO bob.events(member,action) VALUES (%s,%s)", (uid, action))
