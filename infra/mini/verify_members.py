"""Integration probe for two accounts in a disposable, isolated test cluster."""
from datetime import date
import os
import secrets
from fastapi.testclient import TestClient
from app.members import context
from app.members.api import app
from app.repositories import stock_assessments as ranks
from app.db.session import engine
from sqlalchemy import text

assert context.enabled and os.getenv('MEMBER_DSN')=='postgresql://bob_access@127.0.0.1/twin'
with TestClient(app,base_url="https://testserver") as client:
    base='/api/v1/'
    def get(path):
        return client.get(base+path)
    assert get("portfolio/positions").status_code==401
    sessions={}
    for ch in ['1','2']:
        uid=ch*32
        token=secrets.token_urlsafe(32)
        with context.registry() as db:
            db.execute("INSERT INTO bob.sessions(digest,member,expires) VALUES (%s,%s,now()+interval '1 hour')",(context.digest(token),uid))
        sessions[ch]=token
        client.cookies.set(context.cookie,token)
        assert get("account/me").json()["id"]==uid
        assert get("jobs/quality").status_code==403
        assert get("jobs/report-work").status_code==403
        assert get("settings/database-target").status_code==403
        keys=get("settings/runtime-config").json()["editable_keys"]
        assert 'FMP_API_KEY' in keys and not any(k.startswith(('APCA','ALPHA','SEC_')) for k in keys)
        for path in ("portfolio/positions","jobs","settings","stocks/search?q=NVDA","settings/data-diagnostics"):
            res=get(path)
            assert res.status_code==200,(path,res.status_code)
        context.current.set(uid)
        with engine.begin() as session:
            assert session.scalar(text("select current_schema()"))=='bob_u_'+uid
            session.execute(text("insert into app_settings(key,value_json,description) values('test',jsonb_build_object('value',cast(:v as text)),'') on conflict(key) do update set value_json=excluded.value_json"),dict(v=ch))
            assert session.scalar(text("select count(*) from stock_assessment_snapshots")) == 0
            assert session.scalar(text("select count(*) from daily_stock_opportunities")) == 0
            assert session.scalar(text("select count(*) from market_scans where key='stock_screening_summary'")) == 0
        from app.repositories.portfolio_price_archive import append_evidence, save_evidence
        evidence = append_evidence("TEST", "price_bar", {"close": 19}, source="test")
        assert save_evidence([evidence]) == 1
        assert save_evidence([evidence]) == 0
        row=ranks.StockAssessmentSnapshotWrite(ticker='TEST'+ch,name="Sample",as_of=date.today(),overall_score=42,technical_score=44.0,item_json={})
        assert ranks.replace_snapshots([row])==1
    for ch,token in sessions.items():
        uid=ch*32
        context.current.set(uid)
        client.cookies.set(context.cookie,token)
        assert get("account/me").json()['id']==uid
        with engine.connect() as session:
            assert session.scalar(text("select value_json->>'value' from app_settings where key='test'"))==ch
            assert session.scalars(text("select ticker from stock_assessment_snapshots")).all()==['TEST'+ch]
print('Member accounts, write separation, configuration and operator routes OK')

# Owner rights are pinned to an immutable account ID, never a request parameter.
from unittest.mock import patch
from app.members import admin, gateway
from requests import Response
os.environ["DASHBOARD_OWNER_ID"] = "1" * 32
os.environ["APP_PUBLIC_ORIGIN"] = "https://testserver"

def fake_backend(method, url, **kwargs):
    assert url.startswith("http://backend:8000/api/v1/")
    assert not any(key.lower() in ("cookie", "authorization", "x-role") for key in kwargs["headers"])
    reply = Response()
    reply.status_code = 200
    reply.headers["content-type"] = "application/json"
    reply._content = b'{"ok":true}'
    return reply

with TestClient(app,base_url="https://testserver") as client, patch.object(gateway.requests, "request", fake_backend):
    for ch in ("1","2"):
        uid = ch * 32
        client.cookies.set(context.cookie,sessions[ch])
        headers = {"x-member-context": uid, "x-role":"admin"}
        assert client.get(base+"account/me").json()["is_admin"] is (ch=="1")
        assert client.patch(base+"settings",json={"data_jobs_enabled":False},headers=headers).status_code==403
        rs_patch = {"rs_rating_source": "csv_latest"}
        assert client.patch(base+"settings",json=rs_patch,headers=headers).status_code==403
        assert client.patch(base+"admin/settings",json=rs_patch,headers=headers).status_code==(200 if ch=="1" else 403)
        assert client.get(base+"admin/portfolio/positions",headers=headers).status_code==403
        assert client.get(base+"admin/jobs/quality",headers=headers).status_code==(200 if ch=="1" else 403)
        assert client.post(base+"admin/accounts",json={"action":"invite"},headers={"x-member-context":"0"*32}).status_code==401
        if ch=="1":
            assert client.get(base+"portfolio/positions").json()=={"ok":True}
            assert client.patch(base+"settings/runtime-config",json={"values":{"FMP_API_KEY":"test"}},headers=headers).status_code==403
        else:
            assert client.post(base+"admin/accounts",json={"action":"invite"},headers=headers).status_code==403
            assert client.patch(base+"account/me",json={"name":"Administrator","is_admin":True},headers=headers).status_code==200
            assert not client.get(base+"account/me").json()["is_admin"]
with TestClient(admin.app,base_url="https://testserver") as manager:
    assert manager.get("/accounts").status_code==403
    for ch in ("2","1"):
        manager.cookies.set(context.cookie,sessions[ch])
        headers={"x-member-context":ch*32}
        assert manager.get("/accounts", headers=headers).status_code==(200 if ch=="1" else 403)
        assert manager.post("/accounts",json={"action":"disable","id":"1"*32},headers=headers).status_code==403
print("Session, owner, personal settings and central permissions OK")


# The owner already has non-default weights and a tracked non-universe ticker.
from app.services.stock_screening import screen_universe
from app.services.stocks import get_stock_assessment_ranking
context.current.set("2"*32)
from app.services.workspace import add_watchlist_ticker
add_watchlist_ticker("SAMPLE")
result=screen_universe()
assert result["top_daily"]["assessed_count"] == 1, result
assert result["records_written"] == 1, result
row, = get_stock_assessment_ranking().rows
assert row.ticker == "SAMPLE" and row.calculation["weights"]["overall"]["technical"] == 30
print("Personal ranking, separate weights and watchlists OK")

# No production key, real subscription, or external provider is used in this test.
from base64 import urlsafe_b64encode
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from app.services import web_push

def b64(value):
    return urlsafe_b64encode(value).decode().rstrip("=")

signer = ec.generate_private_key(ec.SECP256R1())
os.environ["WEBPUSH_PRIVATE_KEY"] = b64(signer.private_bytes(
    serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
os.environ["WEBPUSH_SUBJECT"] = "https://example.invalid/"
web_push._signer.cache_clear()
with TestClient(app,base_url="https://testserver") as client:
    path = base + "account/push"
    assert client.get(path).status_code == 401
    ids = {}
    keys = {}
    for ch in ("1","2"):
        client.cookies.set(context.cookie,sessions[ch])
        headers = {"x-member-context": ch*32}
        initial = client.get(path).json()
        assert initial["publicKey"] and not initial["devices"]
        point = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        subscription = {"endpoint":"https://web.push.apple.com/test-device-"+ch,
                        "keys":{"auth":b64(os.urandom(16)), "p256dh":b64(point)}}
        keys[ch] = subscription["keys"]["auth"]
        payload = {"label":"Browser", "subscription":subscription}
        assert client.post(path, json=payload).status_code == 401
        for _ in range(2):
            reply = client.post(path, json=payload,headers=headers)
            assert reply.status_code == 200, reply.status_code
        ids[ch] = reply.json()["id"]
        result = client.get(path)
        assert len(result.json()["devices"])==1 and "endpoint" not in result.text and "p256dh" not in result.text
        with patch.object(web_push,"_send",return_value=201) as send:
            assert client.post(path+"/test", json={"id":ids[ch]},headers=headers).status_code==200
            assert send.call_count==1 and send.call_args.args[0]["id"]==ids[ch]
            assert client.post(path+"/test", json={"id":ids[ch]},headers=headers).status_code==429
    client.post(path+"/remove",json={"id":ids["1"]},headers=headers).raise_for_status()
    context.current.set("2"*32)
    assert [r["id"] for r in web_push.devices()]==[ids["2"]]
    with patch.object(web_push,"_send",return_value=410):
        assert not web_push.deliver(web_push.devices(),"monitor")
    assert not client.get(path).json()["devices"]
    # A mere device identifier cannot revoke another member's push.
    from app.members.auth import encode
    password = secrets.token_urlsafe(24)
    with context.registry() as db:
        db.execute("UPDATE bob.accounts SET password=%s WHERE id=%s",(encode(password),"2"*32))
        email = db.execute("SELECT email FROM bob.accounts WHERE id=%s",("2"*32,)).fetchone()["email"]
    login = dict(email=email,password=password,device=ids["1"],device_auth=keys["2"])
    assert client.post(base+"account/login", json=login).status_code==200
    client.cookies.clear()
    client.cookies.set(context.cookie,sessions["1"])
    headers = {"x-member-context":"1"*32}
    assert [d["id"] for d in client.get(path).json()["devices"]]==[ids["1"]]
    assert client.post(base+"account/logout",json={},headers=headers).status_code==200
    with context.registry() as db:
        assert db.execute("SELECT COUNT(*) AS n FROM bob.push_devices").fetchone()["n"]==0
print("Web Push registration, delivery, device isolation, expiry and logout OK")
