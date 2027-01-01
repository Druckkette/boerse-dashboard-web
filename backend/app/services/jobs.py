from __future__ import annotations

from celery.exceptions import CeleryError
from kombu.exceptions import KombuError

from app.repositories import jobs as job_repository
from app.schemas import Job, JobCreateRequest
from app.workers.celery_app import celery_app


class JobConflictError(RuntimeError):
    pass


LIGHTWEIGHT_JOB_QUEUES = {
    "archive_portfolio_prices": "interactive",
    "position_atr_monitor": "monitor",
    "pushover_test": "monitor",
    "refresh_stock_detail": "interactive",
}
JOB_LIST_MAX_RESULT_ITEMS = 5
JOB_LIST_MAX_RESULT_STRING_LENGTH = 500
JOB_LIST_MAX_RESULT_DEPTH = 4
JOB_LIST_MAX_FAILED_TICKERS = 24
JOB_LIST_ITEM_JOB_TYPES = {"yahoo_symbol_diagnostics", "yahoo_symbol_rescue"}


def list_jobs(limit: int = 50, *, personal: bool = False) -> list[Job]:
    from app.members.context import enabled
    if personal or enabled:
        jobs = job_repository.list_jobs(limit=limit, personal=True)
    else:
        jobs = job_repository.list_jobs(limit=limit)
    return [_job_list_summary(job) for job in jobs]


def _job_list_summary(job: Job) -> Job:
    result: dict[str, object] = {}
    truncated = False
    for key, value in job.result.items():
        if value is None or isinstance(value, (bool, int, float)):
            result[str(key)] = value
        elif isinstance(value, str):
            compacted, value_truncated = _compact_result_value(value)
            result[str(key)] = compacted
            truncated = truncated or value_truncated
        elif key == "failed_tickers" and isinstance(value, list):
            result[key] = [str(item) for item in value[:JOB_LIST_MAX_FAILED_TICKERS]]
            truncated = truncated or len(value) > JOB_LIST_MAX_FAILED_TICKERS
        elif key == "items" and job.job_type in JOB_LIST_ITEM_JOB_TYPES and isinstance(value, list):
            compacted, value_truncated = _compact_result_value(value, preserve_list=True)
            result[key] = compacted
            truncated = truncated or value_truncated
        elif key in {"step_durations_seconds", "background_reports"} and isinstance(value, dict):
            result[key] = {str(k): v for k, v in list(value.items())[:20] if isinstance(v, (str, int, float, bool)) or v is None}
        elif isinstance(value, list):
            result[f"{key}_count"] = len(value)
            truncated = True
        elif isinstance(value, dict):
            result[f"{key}_available"] = bool(value)
            truncated = True
    if truncated:
        result = {
            **result,
            "_summary": "Große Ergebnislisten wurden für die Übersicht gekürzt. Vollständige Details beim Aufklappen laden.",
        }
    return job.model_copy(update={"payload": {}, "result": result})


def _compact_result_value(
    value: object,
    *,
    depth: int = 0,
    preserve_list: bool = False,
) -> tuple[object, bool]:
    if depth >= JOB_LIST_MAX_RESULT_DEPTH:
        return "Weitere verschachtelte Details gekürzt.", True
    if isinstance(value, dict):
        result: dict[str, object] = {}
        truncated = False
        for key, item in value.items():
            normalized_key = str(key)
            compacted, item_truncated = _compact_result_value(
                item,
                depth=depth + 1,
                preserve_list=preserve_list,
            )
            result[normalized_key] = compacted
            truncated = truncated or item_truncated
        return result, truncated
    if isinstance(value, list):
        if not preserve_list:
            return {"count": len(value)}, bool(value)
        selected = value[:JOB_LIST_MAX_RESULT_ITEMS]
        result = []
        truncated = len(value) > len(selected)
        for item in selected:
            compacted, item_truncated = _compact_result_value(
                item,
                depth=depth + 1,
                preserve_list=True,
            )
            result.append(compacted)
            truncated = truncated or item_truncated
        return result, truncated
    if isinstance(value, str) and len(value) > JOB_LIST_MAX_RESULT_STRING_LENGTH:
        return value[:JOB_LIST_MAX_RESULT_STRING_LENGTH] + "...", True
    return value, False


def get_job(job_id: str) -> Job | None:
    return job_repository.get_job(job_id)


def start_job(payload: JobCreateRequest) -> Job:
    from app.members import context
    if context.enabled:
        from app.members.tasks import submit
        return submit(payload)
    if str(payload.type) != "refresh_stock_detail":
        return _start_job(payload)
    tickers = _stock_detail_tickers(payload.payload)
    if len(tickers) != 1:
        raise JobConflictError("Ein interaktiver Aktienrefresh benötigt genau einen Ticker.")
    from redis import Redis
    from redis.exceptions import RedisError
    from app.core_config import get_settings
    client = Redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=2)
    lock = client.lock(f"stock-detail:admission:{tickers[0]}", timeout=120, blocking_timeout=3)
    try:
        acquired = lock.acquire()
    except RedisError as exc:
        if payload.requested_by != "beta":
            # Preserve private enqueue/error behavior when Redis is unavailable.
            return _start_job(payload)
        raise JobConflictError("Aktienrefresh derzeit nicht verfügbar. Bitte später erneut versuchen.") from exc
    if not acquired:
        raise JobConflictError("Diese Aktie wird bereits aktualisiert.")
    try:
        for active in job_repository.list_active_jobs(reconcile_stale=payload.requested_by != "beta"):
            if active.job_type == "refresh_stock_detail" and _stock_detail_tickers(active.payload) == tickers:
                return active
        return _start_job(payload)
    finally:
        try:
            if lock.owned():
                lock.release()
        except RedisError:
            # A successful dispatch must never be repeated because mutex release failed.
            pass


def _start_job(payload: JobCreateRequest) -> Job:
    job_type = str(payload.type)
    if job_type == "refresh_stock_detail" and len(_stock_detail_tickers(payload.payload)) != 1:
        raise JobConflictError("Ein interaktiver Aktienrefresh benötigt genau einen Ticker.")
    active_heavy_jobs = [
        job
        for job in job_repository.list_active_jobs(reconcile_stale=payload.requested_by != "beta")
        if str(job.job_type) not in LIGHTWEIGHT_JOB_QUEUES
    ]
    if job_type in {"smart_refresh_market_data", "refresh_stock_assessments"}:
        for active in active_heavy_jobs:
            if active.job_type == job_type and active.payload == payload.payload and active.status == "queued":
                return active
            if active.job_type in {"smart_refresh_market_data", "refresh_stock_assessments"}:
                raise JobConflictError("Ein anderer Markt- oder Bewertungsauftrag läuft. Der neue Auftrag wurde nicht übernommen.")
    if job_type not in {*LIGHTWEIGHT_JOB_QUEUES, "smart_refresh_market_data", "refresh_stock_assessments"} and active_heavy_jobs:
        raise JobConflictError("Ein umfangreicher Auftrag läuft bereits. Starte die nächste Aktualisierung nach seinem Abschluss.")

    job = job_repository.create_job(payload.type, payload.payload, requested_by=payload.requested_by)
    try:
        async_result = celery_app.send_task(
            job_type,
            args=[job.job_id, payload.payload],
            queue=LIGHTWEIGHT_JOB_QUEUES.get(job_type, "default"),
            ignore_result=True,
            expires=job_repository.queued_expiry_seconds(job_type),
            **({"priority": 9} if payload.requested_by == "beta" else {}),
        )
    except (CeleryError, KombuError, OSError, RuntimeError) as exc:
        failed = job_repository.mark_failed(
            job.job_id,
            error_message=f"Job konnte nicht an Redis/Celery übergeben werden: {exc}",
        )
        return failed or job

    updated = job_repository.set_celery_task_id(job.job_id, async_result.id)
    return updated or job


def _stock_detail_tickers(payload: dict) -> list[str]:
    raw = payload.get("tickers")
    values = raw if isinstance(raw, list) else [payload.get("ticker")]
    return list(dict.fromkeys(str(value or "").strip().upper() for value in values if str(value or "").strip()))


def cancel_job(job_id: str) -> tuple[Job | None, bool]:
    job = job_repository.get_job(job_id)
    if job is None:
        return None, False
    if job.status in job_repository.TERMINAL_JOB_STATUSES:
        return job, False

    # Fence publication before asking the broker to discard pending delivery.
    cancelled = job_repository.mark_cancelled(job_id, message="Abbruch gespeichert. Laufende Schritte können noch auslaufen.")
    if not cancelled or cancelled.status != "cancelled":
        return cancelled or job, False
    if job.celery_task_id:
        try:
            celery_app.control.revoke(job.celery_task_id, terminate=False)
        except (CeleryError, KombuError, OSError):
            import logging
            logging.getLogger(__name__).exception("Broker-Widerruf fehlgeschlagen, Abbruch in der Datenbank gespeichert")
    return cancelled, True
