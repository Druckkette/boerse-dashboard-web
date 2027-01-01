"""Separate missing evidence from the outcome of the last network request."""
from datetime import date, timedelta
from types import SimpleNamespace

from sqlalchemy import text

from app.repositories.fundamentals import _missing_required_history_keys

TECHNICAL = {"error", "provider_error", "provider_rate_limited", "sec_access_denied", "archive_stale"}


def recent_listing(meta, today):
    raw = meta.get("listing_date") or meta.get("ipo_date") or (meta.get("enrichment") or {}).get("listing_date")
    try:
        listed = date.fromisoformat(str(raw))
    except ValueError:
        return None
    age = (today - listed).days
    return listed if 0 <= age < 4 * 365 else None


def coverage(meta, fiscal_period, payload):
    if not meta:
        return "missing"
    gaps = _missing_required_history_keys(meta)
    annual = any(k.startswith("annual_") for k in gaps)
    quarter = any("quarter" in k for k in gaps)
    if annual or quarter:
        return "both" if annual and quarter else "annual" if annual else "quarter"
    from app.services.report_refresh import comparable_periods, expected_report_arrived
    details = meta.get("enrichment") or {}
    if not comparable_periods(details, meta.get("instrument_type")):
        return "period"
    snapshot = SimpleNamespace(metadata=details, fiscal_period=fiscal_period)
    return "proof" if expected_report_arrived(snapshot, payload or {}) else "target"


def review_delay(row, tracked, today):
    if row.ticker in tracked or row.attempts < 2 or not row.checked_at:
        return None
    if row.reason not in {"fmp_plan_restricted", "unsupported_taxonomy", "actual_missing_history",
                          "insufficient_operating_history", "unknown_data_gap", "waiting_sec_data"}:
        return None
    if row.expired:
        return "outside", 30
    listed = recent_listing(row.meta or {}, today)
    if listed and row.reason != "waiting_sec_data" and not row.meta.get("predecessor_ciks"):
        age = (today - listed).days
        gaps = _missing_required_history_keys(row.meta)
        if gaps and all(age < (1095 if key.startswith("annual_") else 540) for key in gaps):
            return "recent", 14
    return None


def schedule_reviews(db, tracked, now):
    """Anchor a bounded pause to the last attempt. Never roll it forward on every plan."""
    from app.services.provider_queue import priorities
    held, watched = priorities(db)
    protected = set(tracked) | held | watched
    rows = db.execute(text("""
        SELECT w.key,w.ticker,w.attempts,w.checked_at,w.due_at,w.result_json->>'reason_code' AS reason,
               w.result_json->>'review_pause' AS pause,s.meta,
               (SELECT coalesce(bool_and(u.valid_to IS NOT NULL AND u.valid_to < CURRENT_DATE),false)
                FROM universe_members u WHERE u.ticker=w.ticker) AS expired
        FROM refresh_work_items w
        LEFT JOIN LATERAL (
          SELECT metadata_json AS meta FROM fundamental_snapshots f WHERE f.ticker=w.ticker
          ORDER BY as_of DESC,updated_at DESC LIMIT 1
        ) s ON true
        WHERE w.data_group='statements' AND w.status='waiting_source' AND w.lease_token IS NULL
          AND coalesce(w.payload_json->>'diagnostic_only','false')='false'
        FOR UPDATE OF w SKIP LOCKED
    """)).mappings().all()
    counts = {"outside": 0, "recent": 0, "resumed": 0}
    for row in rows:
        decision = review_delay(row, protected, now.date())
        if row.pause and (not decision or row.pause != decision[0]):
            db.execute(text("""
                UPDATE refresh_work_items SET due_at=least(due_at,:now),
                  result_json=CAST(CAST(result_json AS jsonb) - 'review_pause' AS json)
                WHERE key=:key AND status='waiting_source'
            """), dict(now=now, key=row.key))
            counts["resumed"] += 1
        elif decision and not row.pause:
            kind, days = decision
            due = row.checked_at + timedelta(days=days)
            if due > max(row.due_at, now):
                db.execute(text("""
                    UPDATE refresh_work_items SET due_at=:due,
                      result_json=CAST(CAST(result_json AS jsonb) || jsonb_build_object('review_pause',CAST(:kind AS text)) AS json)
                    WHERE key=:key AND status='waiting_source'
                """), dict(due=due, key=row.key, kind=kind))
                counts[kind] += 1
    return counts
