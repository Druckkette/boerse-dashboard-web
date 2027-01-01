"""Lease, deduplication and restart contracts on a disposable Postgres instance."""
import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.models import RefreshWorkItem
from app.repositories import refresh_work as work


@pytest.fixture
def queue(monkeypatch):
    url = os.environ.get("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Disposable Postgres not configured")
    assert make_url(url).database == "audit_tests"
    engine = create_engine(url)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(work, "SessionLocal", sessions)
    with sessions() as db:
        db.execute(delete(RefreshWorkItem))
        db.commit()
    yield sessions
    with sessions() as db:
        db.execute(delete(RefreshWorkItem))
        db.commit()
    engine.dispose()


def request(revision="baseline", group="statements"):
    return work.WorkRequest("TEST", group, revision, datetime.now(UTC) - timedelta(minutes=1))


def test_deduplication_and_retry_survive_replanning(queue):
    work.enqueue([request(), request()])
    item = work.claim()
    assert item and work.claim() is None
    assert work.finish(item, result={"complete": False}, status="waiting_source", delay=timedelta(hours=2))
    work.enqueue([request()])
    assert work.claim() is None
    group = work.summary()["groups"][0]
    assert (group["group"], group["status"], group["count"], group["due_count"]) == ("statements", "waiting_source", 1, 0)
    assert group["checked_24h"] == 1
    assert group["next_due_at"] is not None


def test_expired_lease_and_old_owner_cannot_finish(queue):
    work.enqueue([request()])
    old = work.claim()
    later = datetime.now(UTC) + timedelta(minutes=6)
    new = work.claim(now=later)
    assert new["token"] != old["token"]
    assert new["attempts"] == 2
    assert not work.heartbeat(old)
    assert not work.finish(old, result={}, status="current", delay=timedelta(days=14))
    assert work.heartbeat(new)
    assert work.finish(new, result={}, status="current", delay=timedelta(days=14))


def test_new_event_during_processing_is_not_lost(queue):
    work.enqueue([request()])
    item = work.claim()
    work.enqueue([request("revision:2026-09-14:earnings")])
    assert work.claim() is None
    assert work.finish(item, result={"complete": True}, status="current", delay=timedelta(days=14))
    next_item = work.claim()
    assert next_item["revision"] == "revision:2026-09-14:earnings"
    assert next_item["previous_result"] == {}


def test_archive_work_only_claimed_when_allowed(queue):
    work.enqueue([request(group="sec13f")])
    assert work.claim() is None
    assert work.claim(allow_sec=True)["data_group"] == "sec13f"


def test_batch_claims_use_distinct_leases_and_cannot_be_reclaimed(queue):
    due = datetime.now(UTC) - timedelta(minutes=1)
    work.enqueue([work.WorkRequest(ticker, "assessment", "baseline", due) for ticker in ("A", "B", "C")])

    first = work.claim()
    rest = work.claim_more("assessment", limit=39)

    assert first is not None
    assert {first["ticker"], *(item["ticker"] for item in rest)} == {"A", "B", "C"}
    assert work.claim() is None
    work.heartbeat_many([first, *rest])
    for item in [first, *rest]:
        assert work.finish(item, result={"complete": True}, status="current", delay=timedelta(days=1))


def test_old_universe_work_does_not_outrank_new_portfolio_work(queue):
    now = datetime.now(UTC)
    work.enqueue([
        work.WorkRequest("OLD", "beta", "baseline", now - timedelta(days=4), priority=80),
        work.WorkRequest("HELD", "statements", "baseline", now - timedelta(minutes=1), priority=10),
    ])

    assert work.claim(now=now)["ticker"] == "HELD"
    assert work.claim(now=now)["ticker"] == "OLD"


def test_report_writes_lock_one_ticker_without_blocking_others(queue, monkeypatch):
    from app.workers.tasks import refresh_report_data as report_task

    engine = queue.kw["bind"]
    monkeypatch.setattr(report_task, "engine", engine)
    with report_task._ticker_lock("A"):
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as other:
            assert not other.scalar(text("SELECT pg_try_advisory_lock(7341502, hashtext('A'))"))
            assert other.scalar(text("SELECT pg_try_advisory_lock(7341502, hashtext('B'))"))
            other.execute(text("SELECT pg_advisory_unlock(7341502, hashtext('B'))"))


def test_baseline_brings_current_statements_forward_without_losing_revision(queue):
    revision = 'revision:2026-09-19:earnings'
    work.enqueue([request(revision)])
    item = work.claim()
    work.finish(item, result={'complete': True}, status='current', delay=timedelta(days=20))
    work.enqueue([request()])
    with queue() as db:
        row = db.get(RefreshWorkItem, 'statements:TEST')
        assert row.status == 'current'
        assert row.result_json == {'complete': True}
    next_item = work.claim()
    assert next_item is not None
    assert next_item['revision'] == revision


def test_baseline_does_not_interrupt_running_statements(queue):
    work.enqueue([request('revision:2026-09-19:earnings')])
    item = work.claim()
    work.enqueue([request()])
    assert work.claim() is None
    assert work.heartbeat(item)

def test_baseline_preserves_filing_identity(queue):
    now = datetime.now(UTC)
    payload = {"filing":"edgar/001.txt","form":"10-Q"}
    work.enqueue([work.WorkRequest("C","statements","revision:20261201",now,50,payload)])
    work.finish(work.claim(), result={"complete":True},status="current",delay=timedelta(days=14))
    work.enqueue([work.WorkRequest("C","statements","baseline",now,50)])
    assert work.claim()["payload"]==payload

def test_periodic_assessment_slot_after_backlog(queue):
    now = datetime.now(UTC).replace(minute=12)
    work.enqueue([
        work.WorkRequest("B","beta","baseline",now-timedelta(hours=3),80),
        work.WorkRequest("A","assessment","baseline",now-timedelta(minutes=6),90)])
    assert work.claim(now=now)["ticker"]=="A"

def test_late_fiftieth_session_wakes_assessment_and_preserves_retry(queue):
    from app.db.models import Instrument, PriceBar
    from app.services.report_planner import first_assessments
    from uuid import uuid4
    symbol="F"+uuid4().hex[:8].upper()
    now=datetime.now(UTC)
    with queue() as db:
        instrument=Instrument(ticker=symbol,name='Test')
        db.add(instrument)
        db.flush()
        target=instrument.id
        db.add_all([PriceBar(instrument_id=target,date=now.date()-timedelta(days=i),source="yfinance",
                            close=1,adj_close=None,fetched_at=now) for i in range(2,51)])
        db.commit()
        requests=first_assessments(db,[symbol,symbol],set(),now)
    try:
        assert len(requests)==work.enqueue(requests)==1
        item=work.claim()
        assert work.finish(item,result={},status="waiting_source",delay=timedelta(days=7))
        assert not work.enqueue(requests)
        assert not work.wake_price_dependents([symbol])["assessment"]
        with queue() as db:
            db.add(PriceBar(instrument_id=target,date=now.date()-timedelta(days=1),source="yfinance",close=1,
                            adj_close=None,fetched_at=datetime.now(UTC)+timedelta(seconds=1)))
            db.commit()
        assert work.wake_price_dependents([symbol])["assessment"]==1
        assert work.claim()["ticker"]==symbol
    finally:
        with queue() as db:
            db.execute(delete(PriceBar).where(PriceBar.instrument_id==target))
            db.execute(delete(Instrument).where(Instrument.id==target))
            db.commit()


def test_dedicated_sec_dispatch_bypasses_backlog_but_preserves_lease_and_backoff(queue):
    work.enqueue([request(), request(group="sec13f")])
    item = work.claim(allow_sec=True, data_group="sec13f")
    assert item["data_group"] == "sec13f"
    assert work.claim(allow_sec=True, data_group="sec13f") is None
    work.finish(item, result={"ok": True}, status="current", delay=timedelta(hours=1))
    work.enqueue([request(group="sec13f")])
    assert work.claim(allow_sec=True, data_group="sec13f") is None
    assert work.claim()["data_group"] == "statements"
