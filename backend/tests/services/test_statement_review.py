from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
import os

import pytest

from app.services import statement_review as review


def test_separate_history_period_target_and_proof(monkeypatch):
    assert review.coverage({}, "", {}) == "missing"
    meta = {"enrichment": {}}
    for expected, gaps in (("quarter", ["eps_quarter_history"]), ("annual", ["annual_eps_history"]),
                           ("both", ["annual_eps_history", "revenue_quarter_history"]), ("period", [])):
        monkeypatch.setattr(review, "_missing_required_history_keys", lambda _: gaps)
        assert review.coverage(meta, "", {}) == expected
    meta["enrichment"]["report_ends"] = {p+k: date.today().isoformat()
        for p in ("Annual", "") for k in ("TotalRevenue", "DilutedEPS")}
    assert review.coverage(meta, "", {}) == "proof"
    assert review.coverage(meta, "", {"expected_period": "2100-01-01"}) == "target"


def test_do_not_slow_down_urgent_requests_errors_or_undated_symbols():
    now = datetime.now(UTC)
    r = SimpleNamespace(ticker="A", attempts=3, checked_at=now, expired=False,
                        reason="fmp_plan_restricted", meta={"listing_date": str(now.date())})
    assert review.review_delay(r, set(), now.date()) == ("recent", 14)
    assert review.review_delay(r, {"A"}, now.date()) is None
    r.reason = "provider_error"
    assert review.review_delay(r, set(), now.date()) is None
    r.reason = "fmp_plan_restricted"
    for listed in ("", "unknown", "2100-01-01", "1970-01-01"):
        r.meta["listing_date"] = listed
        assert review.review_delay(r, set(), now.date()) is None
    r.expired = True
    assert review.review_delay(r, set(), now.date()) == ("outside", 30)
    r.attempts = 1
    assert review.review_delay(r, set(), now.date()) is None


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Needs disposable Postgres")
def test_schedule_is_bounded_reversible_and_never_touches_running_work():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.models import Instrument, Universe, UniverseMember, RefreshWorkItem, Base
    engine = create_engine(os.environ["TEST_POSTGRES_URL"])
    Base.metadata.create_all(engine)
    now = datetime.now(UTC)
    with Session(engine) as db:
        u = Universe(key="review-sample")
        i = Instrument(ticker="QTEST")
        db.add_all([u,i])
        db.flush()
        db.add(UniverseMember(universe_id=u.id,instrument_id=i.id,ticker=i.ticker,
                              valid_from=now.date()-timedelta(days=12),valid_to=now.date()-timedelta(days=2)))
        def work(status):
            return RefreshWorkItem(key="sample-"+status, ticker=i.ticker, data_group="statements",
                       status=status, due_at=now, checked_at=now, attempts=4, revision="test",
                       result_json={"reason_code":"fmp_plan_restricted", "complete":False})
        paused, running = work("waiting_source"), work("running")
        db.add_all([paused,running])
        db.flush()
        assert review.schedule_reviews(db, set(), now)["outside"] >= 1
        db.refresh(paused)
        assert paused.due_at == now+timedelta(days=30)
        assert paused.result_json["review_pause"] == "outside"
        review.schedule_reviews(db, set(), now+timedelta(days=1))
        db.refresh(paused)
        assert paused.due_at == now+timedelta(days=30)
        assert review.schedule_reviews(db, {i.ticker}, now)["resumed"] >= 1
        db.refresh(paused)
        db.refresh(running)
        assert running.due_at == paused.due_at == paused.checked_at == now
        assert "review_pause" not in paused.result_json
        assert paused.status == "waiting_source" and not paused.result_json["complete"]
        db.rollback()
