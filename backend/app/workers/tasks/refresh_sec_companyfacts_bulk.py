"""Nightly SEC bulk refresh on the shared backend cache volume."""
from app.core_config import get_settings
from app.data_sources.sec_companyfacts_cache import refresh_companyfacts_bulk_cache
from app.data_sources.sec_submissions_cache import refresh_submissions_bulk_cache
from app.services.settings import get_runtime_config_value
from app.workers.celery_app import celery_app
from app.workers.data_jobs import paused_data_job


@celery_app.task(name="refresh_sec_companyfacts_bulk", soft_time_limit=7000, time_limit=7200)
def refresh_sec_companyfacts_bulk() -> dict:
    if skipped := paused_data_job():
        return skipped
    agent = get_runtime_config_value("SEC_USER_AGENT") or get_settings().sec_user_agent
    if not agent:
        return {"ok": False, "reason_code": "waiting_sec_data", "error": "SEC_USER_AGENT fehlt"}

    companyfacts = refresh_companyfacts_bulk_cache(agent, max_age_hours=20)
    submissions = refresh_submissions_bulk_cache(agent, max_age_hours=20)
    ok = all(v.get("available") and not v.get("error") for v in (companyfacts, submissions))
    if ok and (companyfacts.get("downloaded") or submissions.get("downloaded")):
        from app.repositories.refresh_work import wake_filing_scan
        wake_filing_scan()
    return {
        "ok": ok,
        **companyfacts,
        "submissions": submissions,
    }
