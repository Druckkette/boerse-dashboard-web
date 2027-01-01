"""One targeted check per interval. No synthetic data and no manual quota resets."""
from datetime import datetime, UTC
import hashlib
from redis import Redis
from sqlalchemy import select, text
from app.db.models import AppSetting, Position, RefreshWorkItem
from app.db.session import SessionLocal
from app.services.settings import get_runtime_config_value
from app.data_sources.alpha_client import fetch_income
from app.core_config import get_settings


def priorities(db):
    positions = set(db.scalars(select(Position.ticker).where(Position.is_open)))
    doc = db.get(AppSetting, "workspace")
    watch = (doc.value_json or {}).get("watchlist", []) if doc else []
    return positions, {str(t).upper() for t in (watch or []) if isinstance(t, str)}


def targets(db):
    held, watched = priorities(db)
    rows = db.execute(text("""
        SELECT w.result_json->>'review_pause' AS pause, w.due_at, w.ticker, w.key, w.revision, w.checked_at, w.priority,
               s.meta->'enrichment'->>'statement_currency' AS currency,
               s.meta->'enrichment'->'raw_series' AS series
        FROM refresh_work_items w JOIN LATERAL (
          SELECT metadata_json AS meta FROM fundamental_snapshots f
          WHERE f.ticker=w.ticker ORDER BY as_of DESC,updated_at DESC LIMIT 1
        ) s ON true
        WHERE w.data_group='statements' AND w.status='waiting_source'
          AND coalesce(w.payload_json->>'diagnostic_only', 'false') = 'false'
          AND s.meta->>'instrument_type'='operating_company'
          AND s.meta->'enrichment'->>'statement_currency' ~ '^[A-Z]{3}$'
    """)).mappings().all()
    now = datetime.now(UTC)
    rows = [r for r in rows if not r.pause or r.due_at <= now or r.ticker in held or r.ticker in watched]
    return sorted(rows, key=lambda x: (x.ticker not in held, x.ticker not in watched, x.priority,
                                      str(x.checked_at or ''), x.ticker))


def fields(series):
    if not isinstance(series, dict):
        return []
    # Only request fields supported by INCOME_STATEMENT. An EPS-only gap is excluded.
    from datetime import date
    wanted = []
    for key in ("TotalRevenue", "AnnualTotalRevenue", "NetIncome"):
        periods = series.get(key) or {}
        if not isinstance(periods, dict):
            continue
        dates = sorted((day for day, value in periods.items() if isinstance(day, str) and value is not None), reverse=True)
        if key == "NetIncome":
            if len(dates) < 4:
                wanted.append(key)
            continue
        try:
            days = [date.fromisoformat(d) for d in dates]
            if len(days) < 3 or any(not any(345 <= (d-p).days <= 385 for p in days) for d in days[:3]):
                wanted.append(key)
        except ValueError:
            continue
    return wanted


def priority_check():
    secret = get_runtime_config_value("ALPHA_VANTAGE_API_KEY")
    if not secret:
        return {"status":"not_configured"}
    day = datetime.now(UTC).strftime("%Y%m%d")
    scope = hashlib.sha256(secret.encode()).hexdigest()[:20]
    with Redis.from_url(get_settings().redis_url, socket_timeout=1, socket_connect_timeout=1) as store:
        if int(store.get(f"provider-usage:{day}:alpha_requests") or 0) >= 25:
            return {"status":"budget"}
        if store.exists("provider-backoff:alpha", "alpha:access:" + scope):
            return {"status":"paused"}
        if not store.set("alpha:priority:slot", "1", nx=True, ex=240):
            return {"status":"busy"}
        with SessionLocal() as db:
            rows = targets(db)
        keys = [f"alpha:priority:{scope}:{r.ticker}" for r in rows]
        blocked = store.mget(keys) if keys else []
        for r,key,skip in zip(rows,keys,blocked):
            if skip:
                continue
            missing = fields(r.series)
            if not missing:
                continue
            if store.exists(f"alpha:income:v2:{scope}:{r.ticker}"):
                continue
            data,note = fetch_income(r.ticker,secret,timeout=12)
            if not data:
                store.set(key,"retry",ex=86400)
                return {"ticker":r.ticker,"status":"unavailable","note":note}
            store.set(key,"checked",ex=7*86400)
            if data["_statement_currency"] != r.currency:
                return {"ticker":r.ticker,"status":"currency_mismatch"}
            from app.data_sources.fundamentals_client import _raw_from_previous_metadata, alpha_additions
            current = _raw_from_previous_metadata({"raw_series": r.series})
            _, additions = alpha_additions(current, data)
            added = [k for k in missing if k in additions]
            if not added:
                return {"ticker":r.ticker,"status":"no_new_period"}
            # Keep filing, priority and history. The normal worker owns the actual write.
            with SessionLocal.begin() as db:
                w=db.get(RefreshWorkItem,r.key,with_for_update=True)
                if (not w or w.status != 'waiting_source' or w.revision != r.revision
                        or w.checked_at != r.checked_at or (w.payload_json or {}).get('diagnostic_only')):
                    return {"ticker":r.ticker,"status":"superseded"}
                w.due_at=datetime.now(UTC)
            return {"ticker":r.ticker,"status":"scheduled","fields":added}
    return {"status":"no_target"}
