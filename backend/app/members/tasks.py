import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime, timezone
import logging
from threading import Lock

from app.workers.archive_schedule import RETRIES, RETRY_DELAY, latest_window
from .gateway import owner
from .context import current, connect, registry

PROCESS_STARTED = datetime.now(timezone.utc)
pool = ThreadPoolExecutor(max_workers=2)
# Keep a single heavy screening pass in memory in the member service.
screen_pool = ThreadPoolExecutor(max_workers=1)
lock = Lock()
logger = logging.getLogger(__name__)


def submit(request, *, automatic=False):
    from app.repositories import jobs
    from app.services.jobs import JobConflictError
    from app.workers.tasks.position_atr_monitor import position_atr_monitor
    from app.workers.tasks.pushover_test import pushover_test
    from app.workers.tasks.scan_chart_patterns import scan_chart_patterns
    from app.workers.tasks.archive_portfolio_prices import archive_portfolio_prices
    from app.workers.tasks.backfill_trade_journal_contexts import backfill_trade_journal_contexts
    from app.workers.tasks.refresh_stock_assessments import refresh_stock_assessments

    allowed = {
        "backfill_trade_journal_contexts": (backfill_trade_journal_contexts, {"limit": 5000}),
        "refresh_stock_assessments": (refresh_stock_assessments, {"source": "member"}),
        "scan_chart_patterns": (scan_chart_patterns, {"repair_prices": False}),
        "pushover_test": (pushover_test, {}),
        "position_atr_monitor": (position_atr_monitor, {"source": "sell_monitor", "force": True}),
        "archive_portfolio_prices": (archive_portfolio_prices, {}),
    }
    kind = str(request.type)
    if kind not in allowed:
        raise JobConflictError("Die zentralen Marktdaten werden automatisch aktualisiert.")
    task, options = allowed[kind]
    with lock:
        for active in jobs.list_active_jobs():
            if active.job_type == kind:
                return active
        job = jobs.create_job(request.type, options, requested_by="scheduler" if automatic else "member")
        executor = screen_pool if kind == "refresh_stock_assessments" else pool
        executor.submit(copy_context().run, run, task, job.job_id, options)
        return job


def run(task, job_id, options):
    from app.repositories import jobs

    try:
        with registry() as db:
            if not db.execute(
                "SELECT id FROM bob.accounts WHERE id=%s AND NOT disabled", (current.get(),)
            ).fetchone():
                jobs.mark_failed(job_id, error_message="Konto nicht aktiv.")
                return
        task.run(job_id, options)
    except Exception:
        job = jobs.get_job(job_id)
        if job and job.status in ("queued", "running"):
            jobs.mark_failed(job_id, error_message="Auftrag fehlgeschlagen.")


def archive_due(db, completed):
    # A member archive runs inside this single API process, with no external
    # queue. Work started by its predecessor cannot still be executing.
    db.execute("""UPDATE jobs SET status='failed',finished_at=now(),heartbeat_at=now(),
        current_step='Archivierung unterbrochen',message='Der Dienst wurde während der Archivierung neu gestartet.',
        error_message='Der Archivlauf wurde durch einen Neustart unterbrochen.'
        WHERE job_type='archive_portfolio_prices' AND status IN ('queued','running')
          AND coalesce(heartbeat_at,created_at) < %s AND created_at < %s""", (PROCESS_STARTED, PROCESS_STARTED))
    existing = db.execute("""SELECT 1 FROM jobs WHERE job_type='archive_portfolio_prices'
        AND (status IN ('queued','running') OR
        (status='done' AND result_json->>'ok'='true' AND result_json->>'completed_day'=%s))
        LIMIT 1""", (completed.isoformat(),)).fetchone()
    return existing is None


def sync_instruments(db):
    db.execute("INSERT INTO instruments SELECT * FROM market_instruments ON CONFLICT DO NOTHING")
    db.execute("""UPDATE instruments i SET sector=m.sector,industry=m.industry,
        metadata_json=m.metadata_json,updated_at=m.updated_at
        FROM market_instruments m WHERE m.id=i.id AND
        (i.updated_at<m.updated_at OR i.metadata_json->>'price_revision'
          IS DISTINCT FROM m.metadata_json->>'price_revision')""")


def ranking_revision(db):
    """Compare the market publication and same-session quote revisions, not just dates."""
    from app.services.market_calendar import expected_us_market_session
    session = expected_us_market_session()
    return db.execute("""SELECT md5(concat_ws('|', %s::date, %s::text,
        (SELECT changed_at FROM market_ranking_revision),
        (SELECT source FROM market_rs_config),
        (SELECT value_json->'assessment_score_weights' FROM app_settings WHERE key='runtime'),
        (SELECT value_json->'watchlist' FROM app_settings WHERE key='workspace'),
        (SELECT max(updated_at) FROM own_fundamentals),
        (SELECT md5(string_agg(ticker, ',' ORDER BY ticker)) FROM positions WHERE is_open),
        (SELECT md5(string_agg(ticker, ',' ORDER BY ticker)) FROM universe_members WHERE valid_to IS NULL),
        (SELECT md5(string_agg(concat_ws(':',instrument_id,open,high,low,close,volume),
                        ',' ORDER BY instrument_id)) FROM price_bars
          WHERE date=%s AND source='yfinance')))""",
        (session.date, session.phase, session.date)).fetchone()[0]


def check_ranking():
    from app.schemas import JobCreateRequest
    with connect() as db:
        if not db.execute("SELECT 1 FROM universe_members WHERE valid_to IS NULL LIMIT 1").fetchone():
            return
        db.execute("""UPDATE jobs SET status='failed',finished_at=now(),
            error_message='Neustart während der Berechnung.'
            WHERE job_type='refresh_stock_assessments' AND status IN ('queued','running')
            AND created_at < %s""", (PROCESS_STARTED,))
        if db.execute("""SELECT 1 FROM jobs WHERE job_type='refresh_stock_assessments'
            AND (status IN ('queued','running') OR
            (status IN ('failed','cancelled') AND finished_at > now()-interval '10 minutes'))
            LIMIT 1""").fetchone():
            return
        previous = db.execute("""SELECT value_json->>'market_revision' FROM app_settings
                                 WHERE key='stock_screening_summary'""").fetchone()
        if previous and previous[0] == ranking_revision(db):
            return
    submit(JobCreateRequest(type="refresh_stock_assessments"), automatic=True)


def scheduled(uid, sync):
    from app.repositories.portfolio_price_archive import archive_cached_inputs
    from app.workers.tasks.check_workspace_alerts import check_workspace_alerts
    from app.workers.tasks.position_atr_monitor import position_atr_monitor
    from app.workers.tasks.archive_portfolio_prices import archive_portfolio_prices
    from app.services.settings import get_app_settings

    token = current.set(uid)
    try:
        with connect() as db:
            if sync:
                sync_instruments(db)
            ledger = db.execute("""SELECT 1 FROM transactions
                WHERE raw_json->>'source'='trade_republic_transactions' LIMIT 1""").fetchone()
            positions = {r[0] for r in db.execute("SELECT ticker FROM positions WHERE is_open")}
            last_check = db.execute("""SELECT max(created_at) FROM jobs
                WHERE job_type='position_atr_monitor'""").fetchone()[0]
        try:
            check_ranking()
        except Exception:
            logger.exception("Personal ranking check failed")
        check_workspace_alerts.run()
        settings = get_app_settings()
        elapsed = (
            (datetime.now(timezone.utc) - last_check).total_seconds()
            if last_check
            else float("inf")
        )
        if (
            positions
            and settings.position_monitor_enabled
            and elapsed >= 60 * settings.position_monitor_interval_minutes
        ):
            position_atr_monitor.run()
        if settings.position_monitor_enabled:
            from app.workers.tasks.flush_position_notifications import flush_position_notifications
            flush_position_notifications.run()
        if sync:
            if positions:
                archive_cached_inputs(positions)
            if ledger:
                from app.services.market_calendar import completed_us_market_session
                with connect() as db:
                    due = archive_due(db, completed_us_market_session().date)
                if due:
                    archive_portfolio_prices.run()
    finally:
        current.reset(token)


def next_sync(last, now):
    window = latest_window(now)
    if last is None or last[0] != window:
        return (window, 0, now)
    _, attempts, started = last
    if attempts < RETRIES and now - started >= RETRY_DELAY:
        return (window, attempts + 1, now)
    return None


async def periodic():
    last = {}
    while True:
        await asyncio.sleep(60)
        try:
            now = datetime.now(timezone.utc)
            with registry() as db:
                rows = db.execute(
                    "SELECT id FROM bob.accounts WHERE password IS NOT NULL AND NOT disabled"
                ).fetchall()
                db.execute(
                    "DELETE FROM bob.sessions WHERE expires<=now() OR last_seen<=now()-interval '2 hours'"
                )
                db.execute("DELETE FROM bob.requests WHERE expires<=now()")
            for row in rows:
                uid = row["id"]
                if owner(uid):
                    continue
                try:
                    attempt = next_sync(last.get(uid), now)
                    if attempt:
                        last[uid] = attempt
                    try:
                        await asyncio.to_thread(scheduled, uid, attempt is not None)
                    finally:
                        if attempt:
                            last[uid] = (attempt[0], attempt[1], datetime.now(timezone.utc))
                    if attempt:
                        last[uid] = (attempt[0], RETRIES, now)
                except Exception:
                    logger.exception("Member scheduled check failed")
            last = {row["id"]: last[row["id"]] for row in rows if row["id"] in last}
        except Exception:
            logger.exception("Member scheduler unavailable")
