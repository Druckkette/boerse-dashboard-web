"""Small independent daily capture: never queued behind the full market universe."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.repositories import jobs
from app.services.portfolio import get_portfolio_curve
from app.services.portfolio_curve_prices import refresh_portfolio_curve_prices
from app.workers.celery_app import celery_app
from app.workers.archive_schedule import RETRIES, RETRY_DELAY


def completed_valuation_day(now: datetime):
    from app.services.market_calendar import completed_us_market_session
    return completed_us_market_session(now).date


@celery_app.task(bind=True, name="archive_portfolio_prices", max_retries=RETRIES)
def archive_portfolio_prices(self, job_id: str | None = None, payload: dict | None = None) -> dict:
    payload = payload or {}
    job = jobs.get_job(job_id) if job_id else None
    if job is None:
        job = jobs.create_job("archive_portfolio_prices", payload, requested_by=str(payload.get("source") or "scheduler"))
    jobs.mark_running(job.job_id, step="Depotkurse dauerhaft sichern")
    result = {}
    try:
        refresh = refresh_portfolio_curve_prices()
        now = datetime.now(ZoneInfo("Europe/Berlin"))
        completed = completed_valuation_day(now)
        curve = get_portfolio_curve(model="execution_history", start_date=date(completed.year, 1, 1))
        # The morning curve can already include the new day. That observation
        # is still provisional and must not reduce last night's coverage.
        closed = [p for p in curve.points if p.date <= completed.isoformat()]
        recent = [p for p in closed if p.date >= (completed - timedelta(days=7)).isoformat()]
        missing = [{"date": p.date, "instruments": p.missing_instruments + (["S&P 500"] if p.sp500_index is None else [])}
                   for p in recent if not p.valuation_complete or p.sp500_index is None]
        history = [dict(date=p.date, instruments=p.missing_instruments) for p in closed if not p.valuation_complete]
        problems = []
        if not refresh.get("archive_ok", False):
            problems.append("Archivierung fehlgeschlagen")
        if curve.model != "execution_history":
            problems.append("Depotkurve aus Buchungen nicht berechenbar")
        elif not any(p.date == completed.isoformat() for p in recent):
            problems.append(f"Bewertung für {completed.isoformat()} fehlt")
        if missing:
            problems.append(f"Depotkurse oder Vergleichsindex für {len(missing)} aktuelle Tage unvollständig")
        result = dict(ok=not problems, partial=not refresh["ok"] or bool(history) or bool(problems),
            completed_day=completed.isoformat(), current_missing=missing, historical_missing=history,
            complete_points=len(closed) - len(history), total_points=len(closed),
            problems=problems, refresh=refresh)
        if problems:
            raise RuntimeError(". ".join(problems))
        if history:
            dates = sorted(row["date"] for row in history)
            result.update(first_gap=dates[0], last_gap=dates[-1])
        jobs.mark_done(job.job_id, result=result,
            message=(f"Depotkurse archiviert. {len(history)} unvollständige Tage "
                     f"zwischen {dates[0]} und {dates[-1]}. Es wurden keine Kurse geschätzt." if history else
                     "Depotkurse archiviert. Einzelne Abrufe blieben offen." if result["partial"] else
                     "Depotkurse vollständig archiviert."))
        return result
    except Exception as exc:
        from app.members.context import enabled as member_mode
        # The personal API runs this task inline. Celery cannot reschedule it there.
        if member_mode or self.request.retries >= self.max_retries:
            jobs.mark_failed(job.job_id, error_message=f"{type(exc).__name__}: {exc}", result=result)
            raise
        retry = datetime.now(ZoneInfo("Europe/Berlin")) + RETRY_DELAY
        waiting = jobs.update_job(job.job_id, status="queued", current_step="Wiederholung geplant",
            message=str(exc)[:300], result_json={**result, "retry_at": retry.isoformat(), "attempt": self.request.retries + 1})
        if not waiting or waiting.status != "queued":
            return result
        raise self.retry(exc=exc, args=(job.job_id, payload), countdown=int(RETRY_DELAY.total_seconds()))
