import pytest
from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.services import daily_opportunities as daily
from app.services.market_calendar import expected_us_market_session, previous_us_market_session_date


DAY = date(2026, 9, 22)


def item(ticker="GOOD", *, score=85, technical=80, rs=90, signals=None, **changes):
    row = {
        "ticker": ticker, "name": ticker, "as_of": DAY.isoformat(),
        "overall_score": score, "technical_score": technical, "fundamental_score": 75,
        "moving_average_score": 80, "chart_behavior_score": 75,
        "rs_rating": rs, "last_close": 100, "dollar_volume_mio": 80,
        "fundamentals_available": True, "rs_line_available": True,
        "volume_ratio_50d": 1.3, "checks": [
            {"category": "trend", "label": label, "passed": True} for label in (signals or [])
        ],
    }
    row.update(changes)
    return row


def bars(*tickers, stock_gain=0.01, spy_gain=0.005):
    result = {}
    for ticker in (*tickers, "SPY"):
        gain = spy_gain if ticker == "SPY" else stock_gain
        result[ticker] = [
            (DAY - timedelta(days=6 - index), 100 * (1 + gain) ** index,
             datetime(2026, 9, 22, 21, tzinfo=UTC))
            for index in range(7)
        ]
    return result


def ranked(items, previous=None, *, price_bars=None):
    return daily.calculate_daily_rows(
        items, previous or {}, price_bars or bars(*(row["ticker"] for row in items)),
        day=DAY, require_fresh_price=False,
    )


def test_improving_high_quality_stock_rises_above_stable_peer():
    rows = ranked([item("RISING", score=85), item("STABLE", score=86)], {
        "RISING": {"overall_score": 80, "technical_score": 72, "rs_rating": 83, "signals_json": [], "rank": 4},
        "STABLE": {"overall_score": 86, "technical_score": 80, "rs_rating": 90, "signals_json": [], "rank": 1},
    })
    assert rows[0]["rank"] == 1
    assert rows[0]["details_json"]["previous_rank"] == 4
    assert rows[0]["details_json"]["overall_score_delta"] == 5


def test_short_term_spike_does_not_admit_weak_stock():
    candidates = [item("STRONG"), item("WEAK", score=60)]
    price_bars = bars("STRONG", "WEAK")
    price_bars["WEAK"][-1] = (DAY, 200, price_bars["WEAK"][-1][2])
    rows = ranked(candidates, price_bars=price_bars)
    assert rows[0]["rank"] == 1
    assert rows[1]["rank"] is None


def test_stable_leader_is_not_rotated_out():
    rows = ranked([item("LEADER", score=96), item("CHALLENGER", score=80)], {
        "LEADER": {"overall_score": 96, "technical_score": 80, "rs_rating": 90, "signals_json": [], "rank": 1},
    })
    assert rows[0]["rank"] == 1
    assert rows[0]["details_json"]["previous_rank"] == 1


def test_falling_rs_reduces_dynamics():
    old = {"overall_score": 85, "technical_score": 80, "rs_rating": 95, "signals_json": []}
    falling = ranked([item(rs=85)], {"GOOD": old})[0]
    stable = ranked([item(rs=95)], {"GOOD": old})[0]
    assert falling["daily_dynamics_score"] < stable["daily_dynamics_score"]
    assert falling["details_json"]["rs_rating_delta"] == -10


def test_new_positive_signal_beats_existing_signal():
    current = item(signals=["Kurs über 21 EMA"])
    baseline = {"overall_score": 85, "technical_score": 80, "rs_rating": 90, "signals_json": []}
    new = ranked([current], {"GOOD": baseline})[0]
    old = ranked([current], {"GOOD": {**baseline, "signals_json": ["Kurs über 21 EMA"]}})[0]
    assert new["daily_dynamics_score"] > old["daily_dynamics_score"]
    assert "Neu: Kurs über 21 EMA" in new["details_json"]["positive_changes"]
    assert "Neu: Kurs über 21 EMA" not in old["details_json"]["positive_changes"]


def test_missing_or_stale_data_excludes_candidates():
    candidates = [item("FRESH"), item("STALE", as_of="2026-09-21"),
                  item("NO_RS", rs=None), item("NO_FUND", fundamentals_available=False),
                  item("LOW_LIQ", dollar_volume_mio=2)]
    rows = ranked(candidates)
    assert [(row["ticker"], row["rank"]) for row in rows] == [
        ("FRESH", 1), ("NO_RS", None), ("NO_FUND", None), ("LOW_LIQ", None),
    ]
    assert ranked([item("MISSING_PRICE")], price_bars={"SPY": bars()["SPY"]})[0]["rank"] is None


def test_negative_volume_cannot_create_positive_bonus():
    price_bars = bars("GOOD")
    price_bars["GOOD"][-1] = (DAY, 90, price_bars["GOOD"][-1][2])
    row = ranked([item(volume_ratio_50d=2)], price_bars=price_bars)[0]
    assert row["details_json"]["components"]["volume"] < 50


def test_us_calendar_handles_weekend_and_previous_session():
    session = expected_us_market_session(datetime(2026, 9, 26, 12, tzinfo=UTC))
    assert session.date == date(2026, 9, 25)
    assert previous_us_market_session_date(date(2026, 9, 28)) == date(2026, 9, 25)


def test_ties_are_sorted_by_quality_then_ticker():
    rows = ranked([item("BBB"), item("AAA")])
    assert sorted(rows, key=lambda row: row["rank"])[0]["ticker"] == "AAA"


def test_api_uses_only_saved_rows_and_supports_fewer_than_three(monkeypatch):
    monkeypatch.setattr(daily, "get_top_daily", lambda: {
        "as_of": DAY.isoformat(), "generated_at": None, "status": "current", "rows": [],
    })
    response = TestClient(app).get("/api/v1/stocks/top-daily")
    assert response.status_code == 200
    assert response.json()["rows"] == []


def history_row(score=80, rs=85, signals=None, available=True, qualified=False, **kw):
    from types import SimpleNamespace
    return SimpleNamespace(ticker="GOOD", rank=None, overall_score=score, rs_rating=rs, signals_json=signals or [],
                           details_json={"comparison_available": available, "candidate_qualified": qualified}, **kw)


def test_negative_changes_include_weak_unranked_tracked_values():
    old = history_row(score=60, rs=76, signals=["Kurs über 50-SMA"])
    now = history_row(score=42, rs=62)
    change = daily._relevant_home_change(now, old)
    assert change["summary"] == "Stärke verloren"
    assert change["details"] == ["Score 60 → 42", "RS 76 → 62", "Entfallen: Kurs über 50-SMA"]


def test_five_point_threshold_and_threshold_crossings():
    assert daily._relevant_home_change(history_row(score=83, rs=88), history_row(score=82, rs=87)) is None
    assert daily._relevant_home_change(history_row(score=75), history_row(score=74))["details"] == ["Score 74 → 75"]
    assert daily._relevant_home_change(history_row(rs=80), history_row(rs=79))["details"] == ["RS 79 → 80"]


@pytest.mark.parametrize("old,now", [(None, history_row()), (history_row(), history_row(available=False)), (history_row(available=False), history_row())])
def test_missing_history_or_unreliable_data_cannot_create_changes(old, now):
    assert daily._relevant_home_change(now, old) is None


def test_new_watchlist_candidate_uses_existing_selection_criteria():
    change = daily._relevant_home_change(history_row(qualified=True), history_row(qualified=False))
    assert change["new_candidate"] is True
    assert change["details"] == ["Tagesauswahl-Kriterien erstmals erfüllt"]


def test_unqualified_rows_keep_comparisons_without_getting_rank():
    row = ranked([item(score=42)], {"GOOD": {"overall_score": 60, "technical_score": 80, "rs_rating": 90, "signals_json": []}})[0]
    assert row["rank"] is None
    assert row["details_json"]["overall_score_delta"] == -18
    assert row["details_json"]["previous_overall_score"] == 60


def test_unfinished_candle_suppresses_home_comparison(monkeypatch):
    monkeypatch.setattr(daily, "daily_bar_is_final", lambda *a, **kwargs: False)
    row = ranked([item(score=42)], {"GOOD": {"overall_score": 60, "technical_score": 80, "rs_rating": 90, "signals_json": []}})[0]
    assert row["details_json"]["overall_score_delta"] is None
    assert row["details_json"]["comparison_available"] is False


def test_small_unreported_decline_cannot_overrule_relevant_rs_improvement():
    change = daily._relevant_home_change(history_row(score=82, rs=95), history_row(score=83, rs=85))
    assert change["details"] == ["RS 85 → 95"]
    assert change["summary"] == "Bewertung verbessert"
    assert change["tone"] == "good"


def test_relevant_improvement_and_decline_have_a_mixed_description():
    change = daily._relevant_home_change(history_row(score=74, rs=95), history_row(score=82, rs=85))
    assert change["summary"] == "Uneinheitliche Veränderungen"
    assert change["tone"] == "warning"


def test_weight_change_cannot_be_reported_as_score_improvement():
    old = {"overall_score": 60, "technical_score": 50, "rs_rating": 90, "signals_json": [], "calculation": {"configuration_hash": "previous"}}
    row = ranked([item(calculation={"configuration_hash": "current"})], {"GOOD": old})[0]
    assert row["details_json"]["overall_score_delta"] is None
    assert row["details_json"]["new_signals"] == []
    assert row["details_json"]["calculation"]["configuration_hash"] == "current"


def test_exact_session_returns_and_weighted_score():
    # Tuesday after a weekend. An extra older price must not shift either horizon.
    fetched = datetime(2026, 9, 22, 21, tzinfo=UTC)
    prices = {
        "GOOD": [(date(2026, 9, i), v, fetched) for i, v in [(14, 50), (15, 100), (21, 100), (22, 104)]],
        "SPY": [(date(2026, 9, i), v, fetched) for i, v in [(14, 100), (15, 100), (21, 100), (22, 101)]],
    }
    old = {"overall_score": 79, "technical_score": 78, "rs_rating": 89, "signals_json": []}
    current = item(score=80, last_close=104, volume_ratio_50d=1.5, signals=["A"])
    row = ranked([current], {"GOOD": old}, price_bars=prices)[0]
    details = row["details_json"]
    assert details["relative_performance_1d"] == details["relative_performance_5d"] == 3
    assert details["components"] == {
        "overall": 58, "technical": 60, "rs": 56, "relative": 74, "volume": 60, "signals": 62,
    }
    assert row["daily_dynamics_score"] == 61.1
    assert row["daily_opportunity_score"] == 73.4


@pytest.mark.parametrize("unusable", ["prior", "today"])
def test_unreliable_comparison_is_neutral_in_score_and_explanation(monkeypatch, unusable):
    if unusable == "today":
        monkeypatch.setattr(daily, "daily_bar_is_final", lambda day, *a, **kw: day < DAY)
    old = {"overall_score": 50, "technical_score": 55, "rs_rating": 70, "rank": 4,
           "signals_json": [], "comparison_available": unusable != "prior"}
    row = ranked([item(signals=["A"])], {"GOOD": old})[0]
    info = row["details_json"]
    assert row["rank"] == 1
    assert info["previous_rank"] is None
    assert info["new_signals"] == info["positive_changes"] == []
    for key in ("overall", "technical", "rs", "signals"):
        assert info["components"][key] == 50
    for key in ("overall_score_delta", "technical_score_delta", "rs_rating_delta"):
        assert info[key] is None


def test_missing_previous_fields_are_not_zero_or_an_empty_checklist():
    row = ranked([item(signals=["A"])], {"GOOD": {"overall_score": None, "technical_score": None}})[0]
    info = row["details_json"]
    assert info["overall_score_delta"] is info["technical_score_delta"] is None
    assert info["new_signals"] == []
    assert all(info["components"][key] == 50 for key in ("overall", "technical", "signals"))


@pytest.mark.parametrize("missing", ["stock", "spy", "unfinished", "nonfinite"])
def test_missing_prior_session_never_extends_one_day_return(missing):
    prices = bars("GOOD")
    if missing in {"stock", "spy"}:
        prices["GOOD" if missing == "stock" else "SPY"].pop(-2)
    elif missing == "unfinished":
        prices["GOOD"][-2] = (date(2026, 9, 21), 95, datetime(2026, 9, 21, 17, tzinfo=UTC))
    else:
        prices["GOOD"][-2] = (date(2026, 9, 21), float("inf"), None)
    info = ranked([item()], price_bars=prices)[0]["details_json"]
    assert info["relative_performance_1d"] is info["relative_performance_5d"] is None
    assert info["components"]["relative"] == 50
    assert info["components"]["volume"] == (56 if missing == "spy" else 50)


@pytest.mark.parametrize(("gain", "ratio"), [(0, 3), (0.01, 0), (-0.01, None)])
def test_flat_price_or_missing_volume_is_neutral(gain, ratio):
    row = ranked([item(volume_ratio_50d=ratio)], price_bars=bars("GOOD", stock_gain=gain))[0]
    assert row["details_json"]["components"]["volume"] == 50


def test_rs_check_and_display_annotations_do_not_multiply_signal_bonus():
    label = "RS-Linie über 21-EMA"
    current = item(signals=[label], positive_signals=[label, "RS-Linie steigt", "Gap"])
    current["signals"] = [
        {"category": "positive", "label": label, "score_relevant": False},
        {"category": "positive", "label": "RS-Linie steigt", "score_relevant": False},
        {"category": "positive", "label": "Gap", "score_relevant": True},
    ]
    row = ranked([current], {"GOOD": {"overall_score": 85, "signals_json": []}})[0]
    assert row["details_json"]["new_signals"] == ["Chart: Gap", label]
    assert row["details_json"]["components"]["signals"] == 74


@pytest.mark.parametrize("key", ["rs", "rs_line", "fundamentals", "institutional"])
def test_only_required_inputs_block_ranking_when_explicitly_stale(key):
    row = ranked([item(data_quality={key: {"status": "stale"}})])[0]
    assert row["rank"] == (1 if key == "institutional" else None)
    assert row["details_json"]["comparison_available"] == (key == "institutional")


def test_holiday_and_weekend_use_us_sessions():
    # Labor Day on Monday, September 7.
    assert daily._comparison_dates(date(2026, 9, 8)) == (date(2026, 9, 4), date(2026, 8, 31))


def test_missing_one_day_endpoint_preserves_exact_five_day_comparison():
    times = datetime(2026, 9, 22, 21, tzinfo=UTC)
    prices = {
        ticker: [(date(2026, 9, 15), 100, times), (DAY, value, times)]
        for ticker, value in (("GOOD", 103), ("SPY", 101))
    }
    details = ranked([item(last_close=103)], price_bars=prices)[0]["details_json"]
    assert details["relative_performance_1d"] is None
    assert details["relative_performance_5d"] == 2
    assert details["components"]["relative"] == 56
    assert details["components"]["volume"] == 50
