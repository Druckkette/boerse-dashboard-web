"""Short background packages; durable rows survive a lost broker message."""
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from time import monotonic

from sqlalchemy import text

from app.db.session import engine
from app.data_sources.provider_usage import capture_provider_usage
from app.data_sources.sec_request import SecRequestError
from app.repositories import jobs, refresh_work
from app.services.report_refresh import refresh_report_group
from app.services.freshness import MAX_TRACKED_FUNDAMENTAL_LAG_DAYS
from app.services.sec13f_schedule import refresh_interval
from app.workers.celery_app import celery_app
from app.workers.data_jobs import paused_data_job


@celery_app.task(name="review_sip", ignore_result=True, time_limit=600)
def review_sip():
    if skipped := paused_data_job():
        return skipped
    from app.data_sources.alpaca_review import review
    return review()


@celery_app.task(name="prioritize_alpha", ignore_result=True, time_limit=90)
def prioritize_alpha():
    if skipped := paused_data_job():
        return skipped
    from app.services.provider_queue import priority_check
    result = priority_check()
    if result.get("ticker"):
        job = jobs.create_job("refresh_report_data", {"source": "alpha_priority"}, requested_by="scheduler")
        jobs.mark_running(job.job_id, step="Alpha Vantage")
        labels = {"scheduled":"Neue Zeiträume zur Prüfung eingeplant", "unavailable":"Daten nicht verfügbar",
                  "currency_mismatch":"Währung abweichend", "superseded":"Neuerer Auftrag vorhanden",
                  "no_new_period":"Keine zusätzlichen Zeiträume"}
        partial = result["status"] in {"unavailable", "currency_mismatch"}
        result = {**result, "ok": not partial, "partial": partial}
        jobs.mark_done(job.job_id, result=result, message=f"Alpha Vantage · {result['ticker']} · {labels[result['status']]}")
    return result


def retry_delay(attempts: int) -> timedelta:
    return timedelta(hours=(2, 8, 24, 48, 96, 168)[min(max(0, attempts - 1), 5)])


def source_retry_delay(item: dict, result: dict | None = None) -> timedelta:
    """Recheck urgent positions quickly, but do not churn broad missing-source work."""
    if (result or {}).get("reason_code") in {"awaiting_snapshot","short_price_history","inactive_price_series"}:
        return timedelta(days=7) if item.get("priority",50)>40 else retry_delay(item.get("attempts",1))
    if (result or {}).get("reason_code") == "archive_stale":
        return timedelta(hours=3)
    if (result or item.get("previous_result") or {}).get("reason_code") == "provider_rate_limited":
        return timedelta(hours=24)
    if (result or item.get("previous_result") or {}).get("reason_code") in {
        "foreign_filer_reporting_structure", "insufficient_operating_history", "actual_missing_history",
    }:
        return timedelta(days=30)
    if item.get("priority", 50) <= 40:
        return retry_delay(item["attempts"])
    return timedelta(days=(1, 3, 7, 14)[min(max(0, item["attempts"] - 1), 3)])


@contextmanager
def _ticker_lock(ticker: str):
    """Serialize statement and beta writes for one ticker across report workers."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("SELECT pg_advisory_lock(7341502, hashtext(:ticker))"), {"ticker": ticker})
        try:
            yield
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(7341502, hashtext(:ticker))"), {"ticker": ticker})


@celery_app.task(name="refresh_report_data", ignore_result=True, soft_time_limit=3500, time_limit=3600)
def refresh_report_data() -> dict:
    if skipped := paused_data_job():
        return skipped
    # refresh_work.claim() uses FOR UPDATE SKIP LOCKED and a per-row lease, so
    # separate report workers can safely process independent items in parallel.
    return _run_package()


@celery_app.task(name="refresh_sec13f_due", ignore_result=True, soft_time_limit=3500, time_limit=3600)
def refresh_sec13f_due() -> dict:
    if skipped := paused_data_job():
        return skipped
    # An independent dispatcher prevents a fundamentals backlog from starving
    # the single leased 13F item. Baseline enqueue preserves due dates/backoff.
    refresh_work.enqueue([refresh_work.WorkRequest("*", "sec13f", "baseline", datetime.now(UTC), 90)])
    return _run_package(data_group="sec13f")


def _run_package(*, data_group: str | None = None) -> dict:
    started = monotonic()
    job = None
    result = {"processed": 0, "completed": 0, "failed": 0, "waiting_source": 0, "changed": 0}
    try:
        for _ in range(1 if data_group else 8):
            if monotonic() - started >= 120:
                break
            if job and jobs.is_cancelled(job.job_id):
                break
            item = (refresh_work.claim(allow_sec=True, data_group=data_group) if data_group
                    else refresh_work.claim(allow_sec=False))
            if item is None:
                break
            if job is None:
                job = jobs.create_job("refresh_report_data", {}, requested_by="scheduler")
                jobs.mark_running(job.job_id, step="Berichtspflege")
            jobs.update_progress(job.job_id, progress=min(90, result["processed"] * 10),
                                 step=f"{item['data_group']}: {item['ticker']}",
                                 message="Fortsetzbare Berichtspflege; Marktzyklus bleibt unabhaengig.", result=result)
            if item["data_group"] == "assessment":
                batch = [item, *refresh_work.claim_more("assessment", limit=39)]
                _run_assessment_batch(batch, job.job_id, result)
                result["processed"] += len(batch)
            else:
                _run_item(item, job.job_id, result)
                result["processed"] += 1
        result["duration_seconds"] = round(monotonic() - started, 2)
        if job:
            failed, completed = result["failed"], result["completed"]
            result["ok"] = not failed and not result.get("shortlist_failed")
            result["partial"] = bool((failed and completed) or result["waiting_source"] or result.get("shortlist_failed"))
            if failed and not completed:
                jobs.mark_failed(job.job_id, result=result, error_message=result.get("last_error") or f"{failed} Arbeitsschritte fehlgeschlagen")
            else:
                jobs.mark_done(job.job_id, result=result, message=result.get("last_error") or
                    f'{completed} abgeschlossen, {result["waiting_source"]} warten auf die Datenquelle.')
        return result
    except Exception as exc:
        if job:
            jobs.mark_failed(job.job_id, error_message=f"{type(exc).__name__}: {exc}"[:500], result=result)
        raise


def _run_item(item: dict, job_id: str, totals: dict) -> None:
    stop = Event()

    def keep_alive():
        while not stop.wait(30):
            try:
                if not refresh_work.heartbeat(item):
                    return
                jobs.update_job(job_id)
            except Exception:
                return

    thread = Thread(target=keep_alive, daemon=True)
    thread.start()
    try:
        if item["data_group"] == "filings":
            from app.services.filing_events import discover_filing_events
            value = discover_filing_events()
            complete = value["ok"]
            delay = timedelta(hours=12 if complete else 3)
            totals["filing_events"] = value["events"]
            totals["filing_date"] = value["latest"]
        elif item["data_group"] == "sec13f":
            from app.services.sec13f import refresh_institutional_13f_from_sec
            value = refresh_institutional_13f_from_sec({"universe": "us_common_stocks", "limit_universe": 10000, "dataset_count": 2})
            complete, delay = bool(value.get("ok")), refresh_interval()
            if value.get("records_written"):
                now = datetime.now(UTC)
                refresh_work.enqueue([
                    refresh_work.WorkRequest(row["ticker"], "assessment", "update:" + now.isoformat(), now, 20)
                    for row in value.get("ticker_breakdown", []) if row.get("status") == "matched"
                ])
        else:
            payload = dict(item["payload"])
            if item["previous_result"].get("complete"):
                payload = {}  # periodic recheck, no old filing target
            with capture_provider_usage() as provider_usage:
                with _ticker_lock(item["ticker"]):
                    value = refresh_report_group(item["ticker"], item["data_group"], payload)
            value["provider_usage"] = dict(provider_usage)
            for metric, count in provider_usage.items():
                totals.setdefault("provider_usage", {})[metric] = totals.setdefault("provider_usage", {}).get(metric, 0) + count
            if item["data_group"]=="beta" and value.get("reason_code")=="waiting_yahoo_data":
                _price_wait(item,value)
            complete = value["complete"]
            delay = (timedelta(days=90 if value.get("reason_code") == "spac_no_operating_history" else
                               365 if value.get("reason_code") in {"not_applicable_for_instrument_type", "non_operating_security"} else
                               7 if item["data_group"] == "beta" else MAX_TRACKED_FUNDAMENTAL_LAG_DAYS - 1)
                     if complete else source_retry_delay(item, value))
            if value.get("changed"):
                totals["changed"] += 1
                now = datetime.now(UTC)
                # A beta backfill can update hundreds of tickers. Let the local
                # calculations finish before the more expensive assessments,
                # which are then claimed in batches of up to 40.
                priority = 90 if item["data_group"] == "beta" else 20
                refresh_work.enqueue([refresh_work.WorkRequest(item["ticker"], "assessment", "update:" + now.isoformat(), now, priority)])
        if not complete:
            totals["waiting_source"] += 1
        else:
            totals["completed"] = totals.get("completed", 0) + 1
        saved = refresh_work.finish(item, result=value, status="current" if complete else "waiting_source", delay=delay)
        if saved and not complete and item.get("next_due_at"):
            due = item["next_due_at"].isoformat()
            totals["next_source_check"] = min(due, totals.get("next_source_check", due))
    except Exception as exc:
        totals["failed"] += 1
        delay = retry_delay(item["attempts"])
        if item["data_group"] == "sec13f":
            delay = min(delay, refresh_interval())
        if item["data_group"] == "filings":
            delay = min(delay, timedelta(hours=2))
        if isinstance(exc, SecRequestError) and exc.retry_after:
            delay = timedelta(seconds=exc.retry_after + 5)
            totals["provider_pause_until"] = (datetime.now(UTC) + timedelta(seconds=exc.retry_after)).isoformat()
        totals["last_error"] = f'{item["data_group"]} {item.get("ticker") or "Gesamtbestand"} · {type(exc).__name__} · {exc}'[:350]
        saved = refresh_work.finish(item, result={"reason_code": getattr(exc, "reason_code", "provider_error")},
                                    status="error", delay=delay, error=f"{type(exc).__name__}: {exc}")
        if saved and item.get("next_due_at"):
            totals["retry_at"] = item["next_due_at"].isoformat()
    finally:
        stop.set()
        thread.join(timeout=2)


def _price_wait(item, result):
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        count, last = db.execute(text("""
          SELECT count(*),max(p.date) FROM price_bars p JOIN instruments i ON i.id=p.instrument_id
          WHERE i.ticker=:ticker AND p.source='yfinance' AND p.date>=CURRENT_DATE-400
          AND (CASE WHEN :kind='beta' THEN p.adj_close ELSE p.close END)>0
        """),dict(ticker=item["ticker"],kind=item["data_group"])).one()
    result.update(price_days=count,last_price_date=str(last) if last else None)
    if not last or (datetime.now(UTC).date()-last).days>14:
        result.update(reason_code="inactive_price_series",reason="Kursreihe veraltet oder leer. Symbol und Börsenstatus prüfen.")
    elif count<91 and item["data_group"]=="beta":
        result.update(reason_code="short_price_history",reason="Zu wenig gemeinsame Kurstage für 90 Renditen.")
    return result


def _run_assessment_batch(items: list[dict], job_id: str, totals: dict) -> None:
    from app.services.stock_screening import screen_universe

    stop = Event()

    def keep_alive() -> None:
        while not stop.wait(30):
            try:
                refresh_work.heartbeat_many(items)
                jobs.update_job(job_id)
            except Exception:
                return

    thread = Thread(target=keep_alive, daemon=True)
    thread.start()
    try:
        try:
            result = screen_universe(source_job_id=job_id, only_tickers=[item["ticker"] for item in items])
            if (result.get("top_daily") or {}).get("ok") is False:
                totals["shortlist_failed"] = True
                totals["last_error"] = result["top_daily"].get("error")
        except Exception as exc:
            for item in items:
                totals["failed"] += 1
                refresh_work.finish(
                    item, result={}, status="error", delay=retry_delay(item["attempts"]),
                    error=f"{type(exc).__name__}: {exc}",
                )
            return
        missing = set(result.get("missing_tickers", []))
        errors = {error["ticker"]: error["error"] for error in result.get("errors", [])}
        for item in items:
            ticker = item["ticker"]
            if ticker in errors:
                totals["failed"] += 1
                refresh_work.finish(
                    item, result={}, status="error", delay=retry_delay(item["attempts"]),
                    error=errors[ticker],
                )
            elif ticker in missing:
                totals["waiting_source"] += 1
                wait = _price_wait(item, {"complete": False, "reason": "Keine bewertbaren Kursdaten."})
                refresh_work.finish(
                    item, result=wait,
                    status="waiting_source", delay=source_retry_delay(item,wait),
                )
            else:
                totals["completed"] = totals.get("completed", 0) + 1
                refresh_work.finish(item, result={"complete": True}, status="current", delay=timedelta(days=3650))
    finally:
        stop.set()
        thread.join(timeout=2)
