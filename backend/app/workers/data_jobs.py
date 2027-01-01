"""Admission for scheduled, shared data updates. Personal monitoring is independent."""
from app.repositories import settings


def paused_data_job(job_id: str | None = None, payload: dict | None = None) -> dict | None:
    # Manual jobs have an ID before dispatch. Beat calls the bound tasks with
    # source=scheduler and invokes periodic dispatchers without arguments.
    if job_id or (payload is not None and payload.get("source") != "scheduler"):
        return None
    if settings.read_settings().get("data_jobs_enabled", True):
        return None
    return {"ok": True, "skipped": True, "reason": "data_jobs_disabled"}
