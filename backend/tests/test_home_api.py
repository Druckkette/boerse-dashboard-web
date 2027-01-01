from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.market import MarketClosePair


client = TestClient(app)


def test_home_contract_tolerates_partial_sources(monkeypatch) -> None:
    from app.api.v1 import home as home_api

    monkeypatch.setattr(home_api, "get_cached_home_dashboard", lambda: {
        "as_of": "2026-09-28", "errors": ["industry_groups"], "priorities": [],
        "priorities_total": 0, "review_positions_count": 0, "opportunities": [], "changes": [],
        "portfolio": {"positions_count": 0, "positions": []}, "industry_groups": [],
        "industry_groups_as_of": None, "watchlist": [], "watchlist_total": 0,
        "market": {"indices": []}, "data_quality": None,
    })

    response = client.get("/api/v1/home")

    assert response.status_code == 200
    assert response.json()["errors"] == ["industry_groups"]


def test_index_summary_uses_two_distinct_persisted_sessions(monkeypatch) -> None:
    from app.services import home

    monkeypatch.setattr(
        home.market_repository,
        "load_latest_close_pair",
        lambda ticker: [
            MarketClosePair(ticker=ticker, date=date(2026, 9, 25), close=100.0),
            MarketClosePair(ticker=ticker, date=date(2026, 9, 28), close=103.5),
        ],
    )
    monkeypatch.setattr(home, "completed_us_market_session", lambda: type("Session", (), {"date": date(2026, 9, 28)})())
    monkeypatch.setattr(home, "daily_bar_is_final", lambda *_: True)

    payload = home._index_summary("^GSPC", "S&P 500")

    assert {key:value for key,value in payload.items() if key != "quote"} == {
        "ticker": "^GSPC", "label": "S&P 500", "as_of": "2026-09-28",
        "previous_as_of": "2026-09-25", "close": 103.5, "previous_close": 100.0,
        "change_pct": 3.5, "status": "available",
    }


def test_index_summary_marks_missing_previous_close_as_partial(monkeypatch) -> None:
    from app.services import home

    monkeypatch.setattr(
        home.market_repository, "load_latest_close_pair",
        lambda ticker: [MarketClosePair(ticker=ticker, date=date(2026, 9, 28), close=100.0)],
    )
    monkeypatch.setattr(home, "completed_us_market_session", lambda: type("Session", (), {"date": date(2026, 9, 28)})())
    monkeypatch.setattr(home, "daily_bar_is_final", lambda *_: True)

    payload = home._index_summary("^IXIC", "Nasdaq")

    assert payload["status"] == "partial"
    assert payload["previous_close"] is None
    assert payload["change_pct"] is None


def test_index_summary_ignores_unconfirmed_intraday_close(monkeypatch) -> None:
    from app.services import home

    monkeypatch.setattr(
        home.market_repository,
        "load_latest_close_pair",
        lambda ticker: [
            MarketClosePair(ticker=ticker, date=date(2026, 9, 25), close=100.0),
            MarketClosePair(ticker=ticker, date=date(2026, 9, 28), close=102.0),
            MarketClosePair(ticker=ticker, date=date(2026, 9, 29), close=99.0),
        ],
    )
    monkeypatch.setattr(home, "completed_us_market_session", lambda: type("Session", (), {"date": date(2026, 9, 28)})())
    monkeypatch.setattr(home, "daily_bar_is_final", lambda value, *_: value != date(2026, 9, 29))

    payload = home._index_summary("^GSPC", "S&P 500")

    assert payload["as_of"] == "2026-09-28"
    assert payload["previous_as_of"] == "2026-09-25"
    assert payload["change_pct"] == 2.0


def test_market_summary_reads_all_home_indices_in_one_batch(monkeypatch) -> None:
    from app.services import home

    monkeypatch.setattr(home, "expected_us_market_session", lambda: SimpleNamespace(phase="closed", date=date(2026, 9, 28)))
    monkeypatch.setattr(home, "completed_us_market_session", lambda: SimpleNamespace(date=date(2026, 9, 28)))
    monkeypatch.setattr(home.market_repository, "get_latest_market_snapshot", lambda: None)
    monkeypatch.setattr(home.market_repository, "list_breadth_daily", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(home, "_market_trend_ampel_for_ticker", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(home, "daily_bar_is_final", lambda *_: True)
    calls: list[list[str]] = []

    def close_rows(tickers: list[str]) -> dict[str, list[MarketClosePair]]:
        calls.append(tickers)
        return {
            ticker: [
                MarketClosePair(ticker=ticker, date=date(2026, 9, 25), close=100.0),
                MarketClosePair(ticker=ticker, date=date(2026, 9, 28), close=101.0),
            ]
            for ticker in tickers
        }

    monkeypatch.setattr(home.market_repository, "load_latest_close_pairs", close_rows)

    payload = home._market_summary()

    assert calls == [["^VIX", "^GSPC", "^IXIC", "^RUT"]]
    assert [item["change_pct"] for item in payload["indices"]] == [1.0, 1.0, 1.0]


@pytest.fixture
def home_market_sources(monkeypatch):
    from app.services import home

    monkeypatch.setattr(home, "expected_us_market_session", lambda: SimpleNamespace(phase="closed", date=date(2026, 10, 2)))
    monkeypatch.setattr(home, "completed_us_market_session", lambda: SimpleNamespace(date=date(2026, 10, 2)))
    monkeypatch.setattr(home.market_repository, "list_breadth_daily", lambda *a, **k: [])
    monkeypatch.setattr(home.market_repository, "load_latest_close_pairs", lambda *a: {})
    monkeypatch.setattr(home, "_selected_market_ampel_logic", lambda: "ibd")
    trends = {ticker: SimpleNamespace(phase=phase, as_of="2026-10-02", price_data_complete=True, phase_reason="Test",
                                    powertrend_state="off", powertrend_formally_active=False,
                                    powertrend_start_date=None, powertrend_pressure_since=None)
              for ticker, phase in (("^GSPC", "rot"), ("^IXIC", "gelb_startschuss"), ("^RUT", "rot"))}
    calls = []

    def load(ticker, *, logic, lookback_days):
        calls.append((ticker, logic))
        trend = trends.get(ticker)
        if isinstance(trend, Exception):
            raise trend
        return trend

    monkeypatch.setattr(home, "_market_trend_ampel_for_ticker", load)
    return home, trends, calls


def test_home_mixed_index_phases_do_not_claim_the_whole_market_is_red(home_market_sources):
    home, _trends, calls = home_market_sources
    summary = home._market_summary()
    assert summary["phase"] is None
    assert summary["index_isolated"] is True
    assert summary["phase_label"] == "Eigenständige Indexampeln"
    assert summary["status"] == "available"
    assert [i["phase"] for i in summary["indices"]] == ["rot", "gelb_startschuss", "rot"]
    assert "Nasdaq Composite: Startschuss" in summary["summary"]
    assert calls == [("^GSPC", "ibd"), ("^IXIC", "ibd"), ("^RUT", "ibd")]


@pytest.mark.parametrize("phase", ["rot", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "neutral"])
def test_home_matching_phases_still_remain_independent_indices(home_market_sources, phase):
    home, trends, _calls = home_market_sources
    for trend in trends.values():
        trend.phase = phase
    summary = home._market_summary()
    assert summary["phase"] is None
    assert all(index["phase"] == phase for index in summary["indices"])


@pytest.mark.parametrize("unavailable", [None, RuntimeError("source unavailable"), "stale", "incomplete"])
def test_home_cannot_promote_an_old_or_incomplete_index_phase(home_market_sources, unavailable):
    home, trends, _calls = home_market_sources
    if unavailable == "stale":
        trends["^IXIC"].as_of = "2026-10-01"
    elif unavailable == "incomplete":
        trends["^IXIC"].price_data_complete = False
    else:
        trends["^IXIC"] = unavailable
    summary = home._market_summary()
    assert summary["phase"] is None
    assert summary["status"] == "partial"
    assert summary["indices"][0]["phase"] == "rot"
    assert summary["indices"][1]["phase_status"] != "available"
    assert "2 von 3" in summary["summary"]


@pytest.fixture
def alert_clock(monkeypatch):
    from app.services import home
    monkeypatch.setattr(home, "completed_us_market_session", lambda: SimpleNamespace(date=date(2026, 9, 28)))
    monkeypatch.setattr(home, "expected_us_market_session", lambda: SimpleNamespace(date=date(2026, 9, 28)))
    return home


def sell_row(**overrides):
    return {"ticker": "APP", "name": "AppLovin", "status": "Verkaufen", "pending_status": "scharf",
            "data_quality_status": "trusted", "recommendation_pct": 50, "primary_signal": "Kurs unter 21 EMA",
            "last_seen_date": "2026-09-28", "generated_at": "2026-09-28T21:30:00Z", **overrides}


def test_confirmed_sell_has_priority_and_tranche(alert_clock):
    rows = alert_clock._portfolio_alerts([
        sell_row(ticker="WAIT", pending_status="in_bestaetigung"), sell_row(),
        sell_row(ticker="BLOCK", data_quality_status="blocked", data_quality_detail="Kursdaten fehlen"),
    ], {"tickers": ["APP", "WAIT", "BLOCK"], "positions": []})
    assert [row["category"] for row in rows] == ["action", "observe", "data"]
    assert rows[0]["recommendation_pct"] == 50
    assert rows[1]["recommendation_pct"] is None
    assert "Bestätigung ausstehend" in rows[1]["detail"]
    assert rows[2]["label"] == "Daten prüfen"
    assert rows[2]["signal"] == "Kurs unter 21 EMA"


@pytest.mark.parametrize("override", [
    {"last_seen_date": "2026-09-25"}, {"last_seen_date": ""}, {"generated_at": None},
    {"generated_at": "2026-09-25T21:00:00Z"}, {"generated_at": "invalid"},
    {"data_quality_status": "limited"},
])
def test_unreliable_or_old_sell_never_shows_action(alert_clock, override):
    row = alert_clock._portfolio_alerts([sell_row(**override)], {"tickers": ["APP"], "positions": []})[0]
    assert row["category"] == "data"
    assert row["recommendation_pct"] is None
    assert row["last_seen_date"] == override.get("last_seen_date", "2026-09-28") or row["last_seen_date"] is None


def test_snoozed_sell_remains_observation(alert_clock):
    row = alert_clock._portfolio_alerts([sell_row(pending_status="snoozed", snoozed_until="2026-09-30")], {"tickers": ["APP"]})[0]
    assert row["category"] == "observe"
    assert "zurückgestellt bis 2026-09-30" in row["detail"]


def test_missing_monitor_and_missing_stop_are_independent(alert_clock):
    rows = alert_clock._portfolio_alerts([], {"tickers": ["APP"], "positions": [{"ticker": "APP", "has_stop": False}]})
    assert len(rows) == 2
    assert {row["label"] for row in rows} == {"Daten prüfen", "Stop fehlt"}
    assert all(row["href"] == "/sell-monitor/APP" for row in rows)


def test_home_changes_keep_scopes_and_actual_comparison_dates(monkeypatch):
    from app.services import home
    monkeypatch.setattr(home.daily_opportunities, "get_home_changes", lambda **_: {
        "as_of": "2026-09-28", "previous_as_of": "2026-09-25", "rows": [{
            "ticker": "APP", "rank": 1, "kind": "score", "summary": "Stärke verloren",
            "details": ["Score 82 → 74", "RS 91 → 84"], "tone": "warning",
        }],
    })
    rows = home._home_changes(portfolio_tickers={"APP"}, watchlist={"APP"})
    assert rows[0]["scopes"] == ["portfolio", "watchlist", "top_stocks"]
    assert rows[0]["details"] == ["Score 82 → 74", "RS 91 → 84"]
    assert rows[0]["previous_as_of"] == "2026-09-25"


def test_watchlist_keeps_tickers_without_assessment() -> None:
    from app.services import home

    rows = home._watchlist_rows(["APP", "MISSING"], [], failed=False)

    assert [row["ticker"] for row in rows] == ["APP", "MISSING"]
    assert all(row["data_status"] == "missing" for row in rows)


@pytest.mark.parametrize("open_tickers", [["SNDK"], []])
def test_home_service_reads_only_persisted_helpers(monkeypatch, open_tickers) -> None:
    from app.services import home

    monkeypatch.setattr(home, "get_workspace_state", lambda: None)
    monkeypatch.setattr(home, "_market_summary", lambda: {"indices": [], "as_of": "2026-09-28"})
    monkeypatch.setattr(home, "get_data_quality_summary", lambda: None)
    monkeypatch.setattr(home.daily_opportunities, "get_top_daily", lambda: {"rows": [], "status": "not_ready"})
    monkeypatch.setattr(home, "_portfolio_summary", lambda: {"positions_count": len(open_tickers), "positions": [], "tickers": open_tickers})
    monkeypatch.setattr(home.sell_state_repository, "list_ranking_snapshot", lambda: ([
        SimpleNamespace(model_dump=lambda **_: {"ticker": "APP", "status": "Verkaufen", "data_quality_status": "trusted"}),
        SimpleNamespace(model_dump=lambda **_: {"ticker": "SNDK", "status": "Verkaufen", "data_quality_status": "trusted"}),
    ], None, ""))
    monkeypatch.setattr(home.stock_assessments, "list_all_snapshots", lambda *_: [])
    monkeypatch.setattr(home.industry_group_repository, "list_home_rankings", lambda **_: (None, []))
    monkeypatch.setattr(home.earnings_repository, "upcoming_earnings_events", lambda *_, **__: [])
    monkeypatch.setattr(home.daily_opportunities, "get_home_changes", lambda **_: {"rows": [], "as_of": None, "previous_as_of": None})

    payload = home.get_home_dashboard()

    assert [row["ticker"] for row in payload["sell_rows"]] == open_tickers
    assert [row["ticker"] for row in payload["priorities"]] == open_tickers
    assert payload["review_positions_count"] == len(open_tickers)
    assert payload["opportunities"] == []
    assert payload["market"]["indices"] == []


def test_home_cache_reuses_a_recent_persisted_snapshot(monkeypatch) -> None:
    from app.services import home

    calls = 0

    def dashboard() -> dict:
        nonlocal calls
        calls += 1
        return {"generated_at": str(calls)}

    monkeypatch.setattr(home, "get_home_dashboard", dashboard)
    monkeypatch.setattr(home, "_home_cache", None)

    assert home.get_cached_home_dashboard()["generated_at"] == "1"
    assert home.get_cached_home_dashboard()["generated_at"] == "1"
    assert calls == 1
    home._home_cache = None


def test_closing_position_invalidates_home_snapshot(monkeypatch) -> None:
    from app.api.v1 import portfolio as portfolio_api
    from app.schemas import PortfolioPositionDeleteResponse
    from app.services import home

    monkeypatch.setattr(home, "_home_cache", (0, "ibd", {"priorities": [{"ticker": "APP"}]}))
    monkeypatch.setattr(portfolio_api, "delete_portfolio_position", lambda ticker: PortfolioPositionDeleteResponse(ticker=ticker, closed=True))

    response = client.delete("/api/v1/portfolio/positions/APP")

    assert response.status_code == 200
    assert response.json()["closed"] is True
    assert home._home_cache is None


@pytest.mark.parametrize("phase,state", [("rot", "on"), ("aufwaertstrend", "under_pressure")])
def test_home_keeps_index_powertrend_independent_of_market_phase(home_market_sources, phase, state):
    home, trends, _ = home_market_sources
    sp500 = trends["^GSPC"]
    sp500.phase = phase
    sp500.powertrend_state = state
    sp500.powertrend_formally_active = True
    sp500.powertrend_start_date = "2026-08-19"
    sp500.powertrend_pressure_since = "2026-09-10" if state == "under_pressure" else None
    index = home._market_summary()["indices"][0]
    assert index["phase"] == phase
    assert index["powertrend"]["state"] == state
    assert index["powertrend"]["start_date"] == "2026-08-19"
    assert index["powertrend"]["pressure_since"] == sp500.powertrend_pressure_since
    assert index["powertrend"]["enabled"]


def test_home_keeps_calendar_changes_and_alerts_separate_and_loads_all_watchlist(monkeypatch, alert_clock):
    home = alert_clock
    tickers = [f"T{i}" for i in range(12)]
    monkeypatch.setattr(home, "get_workspace_state", lambda: SimpleNamespace(watchlist=tickers))
    monkeypatch.setattr(home, "_market_summary", lambda: {"indices": []})
    monkeypatch.setattr(home, "get_data_quality_summary", lambda: None)
    monkeypatch.setattr(home, "_portfolio_summary", lambda: {"positions_count": 1, "positions": [{"ticker": "APP", "name": "AppLovin", "has_stop": True}], "tickers": ["APP"]})
    monkeypatch.setattr(home.sell_state_repository, "list_ranking_snapshot", lambda: ([SimpleNamespace(model_dump=lambda **_: sell_row())], None, ""))
    monkeypatch.setattr(home.daily_opportunities, "get_top_daily", lambda: {"rows": []})
    monkeypatch.setattr(home.daily_opportunities, "get_home_changes", lambda **_: {"rows": [{"ticker": "APP", "details": ["Score 80 → 74"], "rank": None}], "as_of": "2026-09-28", "previous_as_of": "2026-09-25"})
    monkeypatch.setattr(home.industry_group_repository, "list_home_rankings", lambda **_: (None, []))
    requested = []
    monkeypatch.setattr(home.stock_assessments, "list_all_snapshots", lambda values: requested.extend(values) or [])
    today = datetime.now(__import__("zoneinfo").ZoneInfo("Europe/Berlin")).date().isoformat()
    monkeypatch.setattr(home.earnings_repository, "upcoming_earnings_events", lambda *_, **__: [{"ticker": "APP", "date": today, "time": "amc", "source": "fmp"}])
    payload = home.get_home_dashboard()
    assert requested == tickers
    assert len(payload["watchlist"]) == 12
    assert payload["portfolio_alerts"][0]["ticker"] == payload["earnings"]["rows"][0]["ticker"] == payload["changes"][0]["ticker"] == "APP"
    assert "Earnings" not in payload["portfolio_alerts"][0]["detail"]
    assert payload["earnings"]["rows"][0]["time"] == "amc"
    assert payload["earnings"]["rows"][0]["scopes"] == ["portfolio"]
    assert payload["schema_version"] == 2


def test_new_watchlist_candidate_has_explicit_chance_label(monkeypatch):
    from app.services import home
    monkeypatch.setattr(home.daily_opportunities, "get_home_changes", lambda **_: {"rows": [{"ticker": "WATCH", "rank": None, "new_candidate": True, "summary": "Bewertung verbessert", "details": ["Tagesauswahl-Kriterien erstmals erfüllt"]}]})
    assert home._home_changes(portfolio_tickers=set(), watchlist={"WATCH"})[0]["summary"] == "Neue Watchlist-Chance"


@pytest.mark.parametrize("previous_date,complete,expected", [("2026-09-25", True, "gruen"), ("2026-09-24", True, None), ("2026-09-25", False, None)])
def test_home_phase_change_uses_complete_adjacent_shared_calculation(monkeypatch, previous_date, complete, expected):
    from app.services import market
    points = [
        SimpleNamespace(date=previous_date, phase="gruen", price_data_complete=complete, anchor_date=None),
        SimpleNamespace(date="2026-09-28", phase="gelb_rally_unter_druck", price_data_complete=True,
                        anchor_date=None, phase_reason="FTD negiert"),
    ]
    monkeypatch.setattr(market, "_cached_trend_ampel_points", lambda *a, **k: points)
    monkeypatch.setattr(market, "_trend_ampel_metrics", lambda point, **k: {"ticker": "^GSPC", "as_of": point.date, "phase": point.phase, "phase_label": "Rally unter Druck"})
    trend = market._market_trend_ampel_for_ticker("^GSPC", lookback_days=550, logic="ibd")
    assert trend.previous_phase == expected
