"""One market run at a time, with durable delivery identity and loss budget."""
import logging
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Job
from app.db.session import SessionLocal, engine

TYPE = "smart_refresh_market_data"
LOCK = 721652051
log = logging.getLogger(__name__)


def _heartbeat(job_id, stopped):
    while not stopped.wait(25):
        try:
            with SessionLocal.begin() as db:
                db.execute(update(Job).where(
                    Job.job_id == job_id, Job.status == "running",
                ).values(heartbeat_at=datetime.now(UTC)))
        except SQLAlchemyError:
            log.exception("Market heartbeat failed for %s", job_id)


def _claim(task_id, job_id, payload, now):
    with SessionLocal.begin() as db:
        # Only the lock holder may expire an abandoned market execution.
        key = job_id or "job_market_" + uuid5(NAMESPACE_URL, task_id).hex
        db.execute(update(Job).where(
            Job.job_type == TYPE, Job.job_id != key, Job.status == "running",
            Job.heartbeat_at < now - timedelta(minutes=10),
        ).values(status="failed", finished_at=now, current_step="Worker verloren",
                 error_message="Kein Marktworker und kein aktueller Heartbeat."))
        row = db.scalar(select(Job).where(Job.job_id == key).with_for_update())
        if row is None:
            if job_id:
                raise ValueError("Unbekannte Marktjob-ID")
            window = payload.get("scheduled_window")
            if window and payload.get("source") == "scheduler":
                midnight = now.astimezone(ZoneInfo("Europe/Berlin")).replace(
                    hour=0, minute=0, second=0, microsecond=0)
                duplicate = db.scalar(select(Job.job_id).where(
                    Job.job_type == TYPE, Job.requested_by == "scheduler",
                    Job.requested_at >= midnight,
                    Job.payload_json["scheduled_window"].as_string() == window,
                ).limit(1))
                if duplicate:
                    return duplicate, "duplicate"
            row = Job(job_id=key, job_type=TYPE, requested_by=payload.get("source") or "dashboard",
                      status="queued", payload_json=payload, requested_at=now, created_at=now)
            db.add(row)
        if row.job_type != TYPE or row.status not in {"queued", "running"}:
            return key, "closed"
        if row.celery_task_id and row.celery_task_id != task_id:
            return key, "duplicate"
        row.celery_task_id = task_id
        if row.status == "running":
            # Screening publishes atomically. Retry that phase once without replaying
            # completed provider calls, even if the worker died far into the universe.
            resume = row.current_step.startswith("Aktien bewerten ") and any(
                step.get("job_type") == "refresh_stock_assessments"
                for step in (row.result_json or {}).get("actions", [])
            )
            if row.payload_json.get("_market_restart") or (row.progress > 5 and not resume):
                row.status = "failed"
                row.finished_at = now
                row.error_message = f"Worker verloren bei {row.current_step}. Keine weitere automatische Ausführung."
                row.current_step = "Worker verloren"
                return key, "lost"
            row.status = "queued"
            row.payload_json = {**row.payload_json, "_market_restart": True, "_resume_screening": resume}
            row.current_step = "Wiederholung nach Worker-Verlust"
            row.heartbeat_at = now
            return key, "delay"
        row.status = "running"
        row.progress = 5
        row.current_step = "Aktualität prüfen"
        row.started_at = row.heartbeat_at = now
        return key, "run"


def guarded_run(task, job_id, payload, execute):
    # This dedicated session holds no open transaction during provider calls.
    with engine.connect() as lock:
        try:
            acquired = lock.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK})
            lock.commit()
            if not acquired:
                raise task.retry(countdown=60, max_retries=60)
            key, action = _claim(task.request.id, job_id, payload, datetime.now(UTC))
            if action == "delay":
                raise task.retry(countdown=60, max_retries=61)
            if action != "run":
                return {"skipped": True, "reason": action, "job_id": key}
            stopped = Event()
            thread = Thread(target=_heartbeat, args=(key, stopped), daemon=True)
            thread.start()
            try:
                return execute(key, payload)
            finally:
                stopped.set()
                thread.join(timeout=3)
        finally:
            # Close the physical PostgreSQL connection even if the task failed.
            lock.invalidate()
