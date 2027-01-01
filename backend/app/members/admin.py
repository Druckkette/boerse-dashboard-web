"""Internal management API. Checks the live owner session independently."""

import os
import re
import secrets
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from psycopg.errors import UniqueViolation

from .context import audit, cookie, digest, registry, secret

from .gateway import owner
from .auth import identify
from starlette.concurrency import run_in_threadpool


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def authorize_manager(request: Request, call_next):
    actor = await run_in_threadpool(identify, request.cookies.get(cookie))
    if (not actor or not owner(actor["id"])
            or request.headers.get("x-member-context") != actor["id"]
            or request.method not in {"GET", "POST"} or request.url.path != "/accounts"):
        return JSONResponse({"detail": "Verwaltung gesperrt."}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/accounts")
def accounts():
    with registry() as db:
        return db.execute("""SELECT id,name,email,disabled,password IS NOT NULL AS active,
           token_kind,expires,last_login,(SELECT count(*) FROM bob.sessions WHERE member=a.id
           AND expires>now() AND last_seen>now()-interval '2 hours') AS sessions
           FROM bob.accounts a ORDER BY created_at DESC""").fetchall()


class Command(BaseModel):
    action: Literal["invite", "link", "revoke", "disable", "enable", "logout", "delete", "edit"]
    id: str = Field(default="", max_length=32)
    name: str = Field(default="", max_length=64)
    email: str = Field(default="", max_length=254)


@app.post("/accounts")
def manage(data: Command):
    uid, action = data.id, data.action
    if owner(uid):
        raise HTTPException(403, "Das Administratorkonto ist geschützt. Nutze Mein Konto.")
    name, email = data.name.strip(), data.email.strip().lower()
    if action in ("invite", "edit") and (
        not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
    ):
        raise HTTPException(422, "Name und gültige E-Mail-Adresse erforderlich.")
    with registry() as db:
        if action != "invite":
            row = db.execute("SELECT * FROM bob.accounts WHERE id=%s FOR UPDATE", (uid,)).fetchone()
            if not row:
                raise HTTPException(404, "Konto nicht gefunden.")
        try:
            if action == "invite":
                uid = uuid4().hex
                db.execute(
                    "INSERT INTO bob.accounts(id,name,email) VALUES(%s,%s,%s)", (uid, name, email)
                )
                db.execute("SELECT bob.provision(%s,%s)", (uid, secret(uid)))
            elif action == "edit":
                db.execute(
                    "UPDATE bob.accounts SET email=%s,name=%s WHERE id=%s", (email, name, uid)
                )
        except UniqueViolation:
            raise HTTPException(409, "Diese E-Mail-Adresse ist bereits vergeben.")
        audit(db, uid, action)
        if action in ("disable", "enable"):
            db.execute(
                "UPDATE bob.accounts SET disabled=%s WHERE id=%s", (action == "disable", uid)
            )
        if action in ("disable", "edit", "logout"):
            db.execute("DELETE FROM bob.sessions WHERE member=%s", (uid,))
            db.execute("DELETE FROM bob.push_devices WHERE member=%s", (uid,))
        if action in ("disable", "revoke", "edit"):
            db.execute(
                "UPDATE bob.accounts SET token=NULL,expires=NULL,token_kind=NULL WHERE id=%s",
                (uid,),
            )
        if action == "delete":
            if email != row["email"] or (row["password"] and not row["disabled"]):
                raise HTTPException(409, "Konto zuerst sperren und E-Mail-Adresse bestätigen.")
            db.execute("SELECT bob.purge(%s)", (uid,))
        if action in ("invite", "link"):
            if action == "link" and row["disabled"]:
                raise HTTPException(409, "Konto zuerst freigeben.")
            reset = action == "link" and bool(row["password"])
            token = secrets.token_urlsafe(32)
            kind = "reset" if reset else "invite"
            db.execute(
                """UPDATE bob.accounts SET token=%s,token_kind=%s,
                 expires=now()+%s*interval '1 hour' WHERE id=%s""",
                (digest(token), kind, 1 if reset else 72, uid),
            )
            return {"link": os.environ["APP_PUBLIC_ORIGIN"] + "/zugang#" + kind + "=" + token}
    return {"ok": True}
