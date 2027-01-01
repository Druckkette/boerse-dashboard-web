from app.repositories.jobs import reconcile_stale_jobs
from app.workers.celery_app import celery_app
from app.workers.data_jobs import paused_data_job


@celery_app.task(name="reconcile_jobs", ignore_result=True, soft_time_limit=10, time_limit=15)
def reconcile_jobs() -> int:
    return reconcile_stale_jobs()


@celery_app.task(name="refresh_pending_shortlist", ignore_result=True, soft_time_limit=100, time_limit=110)
def refresh_pending_shortlist():
    """Coalesce incremental assessment writes into one publication per interval."""
    if skipped := paused_data_job():
        return skipped
    from app.services.daily_opportunities import get_top_daily, refresh_top_daily, AssessmentChanged
    from app.services.market_calendar import expected_us_market_session
    from app.db.models import StockAssessmentSnapshot
    from app.db.session import SessionLocal
    from app.repositories import jobs
    from sqlalchemy import func, select
    with SessionLocal() as db:
        latest = db.scalar(select(func.max(StockAssessmentSnapshot.as_of)))
    if latest != expected_us_market_session().date:
        return
    top=get_top_daily()
    if top["status"] == "current" or (top.get("awaiting_closes") and top.get("revision_aligned")):
        return
    job = jobs.create_job("refresh_stock_assessments", {"scope": "top_daily"}, requested_by="scheduler")
    jobs.mark_running(job.job_id, step="Tagesliste aus aktualisierten Bewertungen berechnen")
    try:
        result = refresh_top_daily(job_id=job.job_id)
        jobs.mark_done(job.job_id, result=result, message=f'{result["qualified_count"]} qualifizierte Tageskandidaten.')
    except AssessmentChanged:
        jobs.mark_done(job.job_id, result={"ok": False, "partial": True, "superseded": True},
                       message="Neuere Bewertungen vorhanden. Die nächste geplante Prüfung übernimmt die Tagesliste.")
    except Exception as exc:
        jobs.mark_failed(job.job_id, error_message=str(exc)[:240])
        raise
