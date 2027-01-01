from __future__ import annotations

from app.domain.market.constants import DEFAULT_MARKET_UNIVERSE_TICKERS
from app.repositories import jobs as job_repository
from app.services.relative_strength import (
    DEFAULT_RS_BENCHMARK_TICKER,
    DEFAULT_RS_LOOKBACK_DAYS,
    configured_rs_source,
    refresh_external_relative_strength_ratings,
    refresh_selected_relative_strength_ratings,
)
from app.services.universes import resolve_universe_tickers
from app.workers.celery_app import celery_app
from app.workers.data_jobs import paused_data_job
from app.workers.tasks.common import JobCancelled, raise_if_cancelled


@celery_app.task(bind=True, name="refresh_relative_strength")
def refresh_relative_strength(self, job_id: str | None = None, payload: dict | None = None) -> dict:
    if skipped := paused_data_job(job_id, payload or {}):
        return skipped
    payload = payload or {}
    external_only = payload.get("external_only") is True
    source = configured_rs_source()
    if external_only and source != "csv_latest":
        return {"ok": True, "skipped": True, "reason": "Externe RS-Quelle ist deaktiviert."}
    job = job_repository.get_job(job_id) if job_id else None
    if job is None:
        job = job_repository.create_job(
            "refresh_relative_strength",
            payload,
            requested_by=str(payload.get("source") or "scheduler"),
        )

    tickers = [] if external_only else resolve_universe_tickers(
        explicit_tickers=payload.get("tickers"),
        universe_key=payload.get("universe") or "us_common_stocks",
        fallback=DEFAULT_MARKET_UNIVERSE_TICKERS,
        limit=int(payload.get("limit_universe") or 10000),
    )
    benchmark_ticker = str(payload.get("benchmark_ticker") or DEFAULT_RS_BENCHMARK_TICKER).strip().upper()
    lookback_days = int(payload.get("lookback_days") or DEFAULT_RS_LOOKBACK_DAYS)

    job_repository.mark_running(job.job_id, step="RS-Refresh startet")
    try:
        raise_if_cancelled(job.job_id)
        job_repository.update_progress(
            job.job_id,
            progress=20,
            step="Externe RS-Datei abrufen" if external_only else "Kurse für eigene RS-Berechnung laden",
            message="Freds aktuelle CSV wird geladen." if external_only else "Aktienuniversum von Nasdaq und bereinigte Kursreihen von Yahoo laden.",
            result={
                "job_type": "refresh_relative_strength",
                "benchmark_ticker": benchmark_ticker,
                "universe_size": len(tickers),
            },
        )
        raise_if_cancelled(job.job_id)
        job_repository.update_progress(
            job.job_id,
            progress=55,
            step="RS-Daten aktualisieren",
            message=(
                "RS-Ratings werden eigenständig mit der übernommenen Formel und Perzentilen berechnet."
                if source == "computed" and not external_only
                else "Externe RS-Ratings werden unabhängig vom Kurscache importiert." if external_only
                else "Externe RS-Ratings werden importiert; technische RS-Linien werden aus dem Price-Cache ergänzt."
            ),
        )
        result = refresh_external_relative_strength_ratings() if external_only else refresh_selected_relative_strength_ratings(
            tickers=tickers,
            benchmark_ticker=benchmark_ticker,
            lookback_days=lookback_days,
            source=source,
        )
        if result.get("skipped"):
            job_repository.mark_skipped(job.job_id, message=str(result.get("reason") or "Keine Daten."), result=result)
            return result

        job_repository.update_progress(
            job.job_id,
            progress=90,
            step="RS-Ratings schreiben",
            message=f"{result.get('ratings_count', 0)} Ratings wurden verarbeitet.",
            result=result,
        )
        job_repository.mark_done(job.job_id, result=result, message="Relative-Staerke-Ratings aktualisiert.")
        return result
    except JobCancelled:
        job_repository.mark_cancelled(job.job_id)
        return {"ok": False, "cancelled": True, "job_type": "refresh_relative_strength"}
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        job_repository.mark_failed(
            job.job_id,
            error_message=error,
            result={"ok": False, "job_type": "refresh_relative_strength"},
        )
        raise
