"""Only the authenticated account may register, test and revoke its devices."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.members import context
from app.services import web_push

router = APIRouter(prefix="/api/v1/account/push")


class Keys(BaseModel):
    auth: str = Field(pattern=r"^[a-zA-Z0-9_-]{22}={0,2}$")
    p256dh: str = Field(pattern=r"^[a-zA-Z0-9_-]{87}=?$")


class Subscription(BaseModel):
    endpoint: str = Field(max_length=1800)
    keys: Keys


class Registration(BaseModel):
    subscription: Subscription
    label: Literal["iPhone", "iPad", "Mac", "Android", "Windows", "Linux", "Browser"]


class Device(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{64}$")


@router.get("")
def get_config():
    with context.registry() as db:
        rows = db.execute(
            "SELECT id,label,created_at FROM bob.push_devices WHERE member=%s ORDER BY created_at DESC",
            (context.current.get(),),
        ).fetchall()
    return {"publicKey": web_push.public_key(), "devices": rows}


@router.post("")
def subscribe(data: Registration, request: Request):
    if not web_push.public_key():
        raise HTTPException(503, "Web-Push ist auf dem Server nicht eingerichtet.")
    subscription = data.subscription.model_dump()
    try:
        web_push.validate_subscription(subscription)
    except ValueError:
        raise HTTPException(422, "Ungültiges Push-Abonnement oder unbekannter Push-Dienst.") from None
    uid = context.current.get()
    key = context.digest(data.subscription.endpoint)
    with context.registry() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("push-" + uid,))
        count = db.execute(
            "SELECT count(*) AS n FROM bob.push_devices WHERE member=%s AND id<>%s", (uid, key)
        ).fetchone()["n"]
        if count >= web_push.MAX_DEVICES:
            raise HTTPException(409, "Bitte zuerst ein anderes Gerät entfernen.")
        row = db.execute(
            """INSERT INTO bob.push_devices AS d (id,member,subscription,label,session_digest)
               VALUES (%s,%s,%s,%s,%s)
               ON CONFLICT(id) DO UPDATE SET subscription=excluded.subscription,
                   label=excluded.label,session_digest=excluded.session_digest
               WHERE d.member=excluded.member RETURNING id""",
            (key, uid, Jsonb(subscription), data.label, context.digest(request.cookies[context.cookie])),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Bitte dieses Browser-Abonnement zuerst zurücksetzen.")
    return {"id": key}


@router.post("/remove")
def remove(device: Device):
    with context.registry() as db:
        db.execute("DELETE FROM bob.push_devices WHERE member=%s AND id=%s", (context.current.get(), device.id))
    return {"ok": True}


@router.post("/test")
def test_push(device: Device):
    with context.registry() as db:
        row = db.execute(
            """UPDATE bob.push_devices SET tested_at=now() WHERE member=%s AND id=%s
               AND (tested_at IS NULL OR tested_at<now()-interval '15 seconds') RETURNING id,subscription""",
            (context.current.get(), device.id),
        ).fetchone()
        if not row:
            raise HTTPException(429, "Gerät nicht verfügbar. Warte vor dem nächsten Test 15 Sekunden.")
    if not web_push.deliver([row], "test"):
        raise HTTPException(502, "Push-Dienst nicht erreichbar oder Abo abgelaufen. Bitte erneut aktivieren.")
    return {"ok": True}
