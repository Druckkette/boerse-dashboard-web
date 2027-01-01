from __future__ import annotations

from app.repositories import jobs as job_repository
from app.services.stocks import refresh_stock_assessment_snapshots
from app.workers.celery_app import celery_app
from app.workers.tasks.common import JobCancelled, raise_if_cancelled


def _late_price_symbols():
    """Only revisit existing assessments with a newly fetched, final daily bar."""
    from sqlalchemy import text
    from app.db.session import SessionLocal
    from app.services.market_calendar import expected_us_market_session

    session = expected_us_market_session()
    if session.phase != "closed" or not session.close_at:
        return []
    with SessionLocal() as db:
        return list(db.scalars(text("""
            SELECT DISTINCT s.ticker
            FROM stock_assessment_snapshots s
            JOIN instruments i ON i.ticker=s.ticker
            JOIN price_bars p ON p.instrument_id=i.id
            WHERE p.source='yfinance' AND p.date=:day AND p.fetched_at>=:closed_at
              AND p.fetched_at>s.generated_at AND s.as_of<=p.date
              AND p.low>0 AND p.open IS NOT NULL AND p.close IS NOT NULL
              AND p.low<=least(p.open,p.close) AND p.high>=greatest(p.open,p.close)
              AND p.high<'Infinity'::float8
            ORDER BY s.ticker
        """), {"day": session.date, "closed_at": session.close_at}))


def refresh_late_assessments(job_id):
    from app.services.stock_screening import screen_universe
    from app.services.daily_opportunities import refresh_top_daily
    tickers = _late_price_symbols()
    if not tickers:
        return dict(ok=True, records_seen=0, records_written=0)
    raise_if_cancelled(job_id)
    result = screen_universe(only_tickers=tickers, source_job_id=job_id)
    raise_if_cancelled(job_id)
    if result.get("records_written"):
        job_repository.update_progress(job_id, progress=96, step="Tagesauswahl nach Kurskorrekturen prüfen",
                                       message=f"{len(tickers)} Bewertungen überprüft.")
        result["top_daily"] = refresh_top_daily(job_id=job_id)
    return result


@celery_app.task(bind=True, name="refresh_stock_assessments", soft_time_limit=3600, time_limit=3660)
def refresh_stock_assessments(self, job_id: str | None = None, payload: dict | None = None) -> dict:
    payload = payload or {}
    job = job_repository.get_job(job_id) if job_id else None
    if job is None:
        job = job_repository.create_job(
            "refresh_stock_assessments",
            payload,
            requested_by=str(payload.get("source") or "scheduler"),
        )
    job_repository.mark_running(job.job_id, step="Aktienranking vorbereiten")
    try:
        raise_if_cancelled(job.job_id)
        job_repository.update_progress(
            job.job_id,
            progress=5,
            step="Kandidaten laden",
            message=("Nachgelieferte Schlusskurse mit den Bewertungen abgleichen."
                     if payload.get("scope") == "late_closes" else
                     "Das gesamte Aktienuniversum wird anhand der gespeicherten Scores und Kriterien bewertet."),
        )
        if payload.get("scope") == "late_closes":
            result = refresh_late_assessments(job.job_id)
        else:
            result = refresh_stock_assessment_snapshots(source_job_id=job.job_id)
        raise_if_cancelled(job.job_id)
        job_repository.mark_done(
            job.job_id,
            result=result,
            message=f"{result.get('records_written', 0)} Aktienbewertungen vorbereitet.",
        )
        return result
    except JobCancelled:
        job_repository.mark_cancelled(job.job_id)
        return {"ok": False, "cancelled": True, "job_type": "refresh_stock_assessments"}
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        job_repository.mark_failed(
            job.job_id,
            error_message=error,
            result={"ok": False, "job_type": "refresh_stock_assessments"},
        )
        raise
