from datetime import UTC, date, datetime, timedelta
import json

import pandas as pd
import pytest

from app.data_sources import sec13f_live as live
from app.data_sources.sec13f_client import matched_manager_comparisons
from app.services.sec13f_schedule import refresh_interval


@pytest.mark.parametrize("day,hours", [("2026-11-17", 1), ("2026-11-23", 1),
    ("2026-11-24", 4), ("2026-02-01", 1), ("2026-05-16", 1),
    ("2026-08-15", 1), ("2026-12-15", 4)])
def test_filing_season_cadence(day, hours):
    assert refresh_interval(datetime.fromisoformat(day).replace(tzinfo=UTC)) == timedelta(hours=hours)


def test_incremental_overlap_preserves_history_and_weekly_reconciles_removals(tmp_path, monkeypatch):
    today = datetime.now(UTC).date()
    since = today - timedelta(days=20)
    old = {"accession": "old", "filing_date": (today - timedelta(days=10)).isoformat(), "period": "1900-03-31"}
    new = {"accession": "new", "filing_date": today.isoformat(), "period": "1900-03-31"}
    searches = []
    responses = iter([[old], [new], [new]])
    def discover(start, end, **kwargs):
        searches.append(start)
        return next(responses)
    monkeypatch.setattr(live, "discover_filings", discover)
    args = dict(since=since, baseline="2026-06-30", previous="2026-03-31", cache_dir=tmp_path, user_agent="test")
    live.build_live_dataset(**args)
    _, status = live.build_live_dataset(**args)
    assert searches == [since, today - timedelta(days=3)]
    assert status["discovered_count"] == 2
    state_path = tmp_path / "live-state.json"
    state = json.loads(state_path.read_text())
    state["full_checked_on"] = (today - timedelta(days=7)).isoformat()
    state_path.write_text(json.dumps(state))
    _, status = live.build_live_dataset(**args)
    assert searches[-1] == since
    assert status["discovered_count"] == 1
    assert not status["incremental_search"]


def test_search_failure_keeps_successful_checkpoint_and_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "discover_filings", lambda *a, **kw: [])
    args = dict(since=date(2026, 9, 1), baseline="2026-06-30", previous="2026-03-31", cache_dir=tmp_path, user_agent="test")
    path, _ = live.build_live_dataset(**args)
    state = (tmp_path / "live-state.json").read_bytes()
    def fail(*args, **kwargs):
        raise RuntimeError("SEC unavailable")
    monkeypatch.setattr(live, "discover_filings", fail)
    with pytest.raises(RuntimeError, match="unavailable"):
        live.build_live_dataset(**args)
    assert path.is_file()
    assert (tmp_path / "live-state.json").read_bytes() == state


def test_same_manager_comparison_handles_exits_new_positions_and_missing_quarters():
    periods = ["2026-06-30", "2026-09-30"]
    submissions, holdings = [], []
    # Both-quarter reporters: 1 adds, 2 exits, 3 opens a new position.
    # 4 has no current report, 5 no prior report, 6 only an additive amendment.
    for manager, quarters in [("1", periods), ("2", periods), ("3", periods),
                              ("4", periods[:1]), ("5", periods[1:]), ("6", periods)]:
        for period in quarters:
            orphan = manager == "6" and period == periods[1]
            submissions.append({"ACCESSION_NUMBER": manager + period, "CIK": manager,
                "period_date": date.fromisoformat(period), "filing_date": date(2026, 11, 1),
                "SUBMISSIONTYPE": "13F-HR/A" if orphan else "13F-HR",
                "AMENDMENTTYPE": "NEW HOLDINGS" if orphan else ""})
    for manager, prev, cur in [("1", 100, 150), ("2", 40, 0), ("3", 0, 20),
                                ("4", 10000, None), ("5", None, 10000), ("6", 500, 600)]:
        for period, shares in zip(periods, [prev, cur]):
            if shares:
                holdings.append({"period": period, "CUSIP": "037833100", "CIK": manager, "shares": shares})
    result = matched_manager_comparisons(pd.DataFrame(holdings),
        pd.DataFrame([{"cusip": "037833100", "ticker": "AAPL"}]),
        [pd.DataFrame(submissions)], periods[1], periods[0])["AAPL"]
    assert result["reporting_managers_count"] == 3
    assert result["matched_holders_count"] == 3
    assert result["previous_shares"] == 140
    assert result["current_shares"] == 170
    assert result["increased_count"] == 2
    assert result["decreased_count"] == 1
    assert result["new_positions_count"] == result["exited_positions_count"] == 1
    assert result["trend"] == "positive"
    assert result["shares_delta_pct"] == pytest.approx(100 * 30 / 140)


def test_no_common_reporters_does_not_invent_a_comparison():
    assert matched_manager_comparisons(pd.DataFrame(), pd.DataFrame(), [],
        "2026-09-30", "2026-06-30") == {}


def test_hourly_refresh_keeps_two_derived_archives_and_all_originals(tmp_path):
    from app.services.sec13f import _prune_live_artifacts
    files = [tmp_path / ("live-" + str(n) * 64 + ".zip") for n in range(4)]
    for path in files:
        path.write_bytes(b"derived")
    originals = tmp_path / "filings"
    originals.mkdir()
    original = originals / "submission.txt.gz"
    original.write_bytes(b"original")
    unrelated = tmp_path / "live-not-a-generated-cache.zip"
    unrelated.write_bytes(b"keep")
    (tmp_path / "live-state.json").write_text(json.dumps({"artifact": files[0].name}))
    _prune_live_artifacts(tmp_path)
    assert files[0].exists()
    assert sum(path.exists() for path in files) == 2
    assert original.read_bytes() == b"original"
    assert unrelated.exists()
