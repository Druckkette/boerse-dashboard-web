import hashlib
import hmac
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .context import audit, cookie, current, digest, registry

router = APIRouter(prefix="/api/v1/account")
ttl = 12 * 3600


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)
    token: str = Field(default="", max_length=100)
    device_auth: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{22}={0,2}$")
    device: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


class Change(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)


class Profile(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    design: Literal["classic", "product", "journal", "studio"] | None = None


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600000).hex()


def encode(password):
    if len(password.strip()) < 12:
        raise HTTPException(422, "Bitte mindestens 12 Zeichen verwenden.")
    salt = secrets.token_hex(16)
    return salt + ":" + derive(password, salt)


def valid(password, stored):
    salt, hashed = (stored or "dummy:invalid").split(":")
    return hmac.compare_digest(derive(password, salt), hashed)


def throttle(key):
    # Commit failed attempts too. Keys never contain plain addresses.
    with registry() as db:
        db.execute("DELETE FROM bob.requests WHERE expires<=now()")
        for bucket, limit in [("all", 150), (digest(key), 10)]:
            count = db.execute(
                """INSERT INTO bob.requests VALUES (%s,1,now()+interval '10 minutes')
                ON CONFLICT(key) DO UPDATE SET hits=bob.requests.hits+1 RETURNING hits""",
                (bucket,),
            ).fetchone()
            if count["hits"] > limit:
                raise HTTPException(
                    429, "Zu viele Versuche. Bitte in zehn Minuten erneut versuchen."
                )


def identify(token):
    if not token or len(token) != 43:
        return None
    with registry() as db:
        return db.execute(
            """UPDATE bob.sessions s SET last_seen=now() FROM bob.accounts a
            WHERE s.digest=%s AND a.id=s.member AND NOT a.disabled AND s.expires>now()
            AND s.last_seen>now()-interval '2 hours' RETURNING a.id,a.email,a.name,a.design""",
            (digest(token),),
        ).fetchone()


def start_session(db, response, uid):
    key = secrets.token_urlsafe(32)
    db.execute(
        "DELETE FROM bob.sessions WHERE expires<=now() OR last_seen<=now()-interval '2 hours'"
    )
    db.execute(
        "INSERT INTO bob.sessions(digest,member,expires) VALUES (%s,%s,now()+interval '12 hours')",
        (digest(key), uid),
    )
    response.set_cookie(cookie, key, secure=True, httponly=True, samesite="lax", max_age=ttl)
    return key


@router.post("/login")
def login(data: Login, response: Response):
    email = data.email.strip().lower()
    throttle(email)
    with registry() as db:
        row = db.execute(
            """SELECT *,expires>now() AS fresh FROM bob.accounts
                            WHERE email=%s AND NOT disabled FOR UPDATE""",
            (email,),
        ).fetchone()
        if data.token:
            if (
                not row
                or not row["fresh"]
                or not hmac.compare_digest(row["token"] or "", digest(data.token))
            ):
                raise HTTPException(
                    401, "Link ungültig oder abgelaufen. Bitte prüfe auch die E-Mail-Adresse."
                )
            uid = row["id"]
            db.execute(
                """UPDATE bob.accounts SET password=%s,token=NULL,token_kind=NULL,expires=NULL
                          WHERE id=%s""",
                (encode(data.password), uid),
            )
            db.execute("DELETE FROM bob.sessions WHERE member=%s", (uid,))
            db.execute("DELETE FROM bob.push_devices WHERE member=%s", (uid,))
            audit(db, uid, row["token_kind"] + "_used")
        elif not valid(data.password, row and row["password"]):
            raise HTTPException(
                401, "E-Mail-Adresse oder Passwort stimmt nicht oder das Konto ist gesperrt."
            )
        uid = row["id"]
        db.execute("UPDATE bob.accounts SET last_login=now() WHERE id=%s", (uid,))
        key = start_session(db, response, uid)
        # On shared browsers an old subscription can outlive an expired session.
        if data.device and data.device_auth:
            # Only a client holding the subscription secret may detach an expired account on this browser.
            db.execute(
                "DELETE FROM bob.push_devices WHERE id=%s AND member<>%s AND subscription->'keys'->>'auth'=%s",
                (data.device, uid, data.device_auth),
            )
            db.execute("UPDATE bob.push_devices SET session_digest=%s WHERE id=%s AND member=%s",
                       (digest(key), data.device, uid))
        audit(db, uid, "login")
    return {"ok": True}


@router.get("/me")
def profile(request: Request):
    return request.state.member


@router.patch("/me")
def edit(data: Profile):
    if data.name is not None and not data.name.strip():
        raise HTTPException(422, "Bitte einen Namen eingeben.")
    with registry() as db:
        db.execute(
            "UPDATE bob.accounts SET name=coalesce(%s,name),design=coalesce(%s,design) WHERE id=%s",
            (data.name and data.name.strip(), data.design, current.get()),
        )
    return {"ok": True}


@router.post("/password")
def password_change(data: Change, response: Response):
    uid = current.get()
    throttle(uid)
    with registry() as db:
        row = db.execute(
            "SELECT password FROM bob.accounts WHERE id=%s AND NOT disabled FOR UPDATE", (uid,)
        ).fetchone()
        if not row or not valid(data.password, row["password"]):
            raise HTTPException(403, "Aktuelles Passwort stimmt nicht.")
        db.execute(
            "UPDATE bob.accounts SET password=%s,token=NULL,expires=NULL,token_kind=NULL WHERE id=%s",
            (encode(data.new_password), uid),
        )
        db.execute("DELETE FROM bob.sessions WHERE member=%s", (uid,))
        start_session(db, response, uid)
        db.execute("DELETE FROM bob.push_devices WHERE member=%s", (uid,))
        audit(db, uid, "password_changed")
    return {"ok": True}


class Logout(BaseModel):
    device: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


@router.post("/logout")
def logout(request: Request, response: Response, everywhere: bool = False, data: Logout | None = None):
    with registry() as db:
        db.execute(
            "DELETE FROM bob.sessions WHERE member=%s AND (%s OR digest=%s)",
            (current.get(), everywhere, digest(request.cookies[cookie])),
        )
        db.execute(
            "DELETE FROM bob.push_devices WHERE member=%s AND (%s OR session_digest=%s OR id=%s)",
            (current.get(), everywhere, digest(request.cookies[cookie]), data.device if data else None),
        )
        audit(db, current.get(), "logout_all" if everywhere else "logout")
    response.delete_cookie(cookie, secure=True, httponly=True, samesite="lax")
    return {"ok": True}
