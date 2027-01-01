from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.domain.market.ampel import (
    AMPEL_RULESET_VERSION, POWER_TREND_RULESET_VERSION, _compute_ampel_frame,
    _count_active_distribution_days, _trend_ampel_point, add_trend_indicators,
    compute_trend_ampel, detect_distribution_days,
)
from app.schemas import MarketOverviewResponse
from app.services import market
from tests.domain.market.test_trend_ampel_book_logic import _book_frame, _uptrend_ready_frame


@pytest.mark.parametrize("close,expected", [(99.801, False), (99.8, True), (99.799, True)])
def test_distribution_uses_unrounded_inclusive_two_tenths_percent(close, expected):
    frame = pd.DataFrame({"Close": [100., close], "Volume": [1000., 1100.],
                          "High": [100., 100.], "Vol_SMA50": [500., 500.],
                          "Pct_Change": [0., -0.2], "Closing_Range": [0.5, 0.5]})
    assert bool(detect_distribution_days(frame).iloc[-1]["Is_Distribution"]) is expected


@pytest.mark.parametrize("previous,current", [(1200., 1100.), (1000., 1000.), (0., 1100.),
    (np.nan, 1100.), (np.inf, 1100.), (1000., np.nan), (1000., np.inf), (1000., 0.)])
def test_distribution_needs_two_finite_positive_volumes_and_a_real_increase(previous, current):
    frame = pd.DataFrame({"Close": [100., 99.], "High": [100., 100.], "Volume": [previous, current],
                          "Vol_SMA50": [500., 500.], "Pct_Change": [0., -1.], "Closing_Range": [.5, .5]})
    assert not bool(detect_distribution_days(frame).iloc[-1]["Is_Distribution"])


def test_distribution_expires_permanently_on_exact_five_percent_intraday_recovery():
    mask = pd.Series([True, False, False, False])
    result = _count_active_distribution_days(mask, pd.Series([100., 101., 99., 98.]),
        recovery_gain_pct=5., high=pd.Series([100., 105., 100., 99.]))
    assert list(result) == [1, 0, 0, 0]


def test_distribution_expires_at_age_twenty_five_sessions_not_calendar_days():
    index = pd.bdate_range("2026-01-02", periods=26)
    result = _count_active_distribution_days(pd.Series([True] + [False] * 25, index=index),
        pd.Series([100.] * 26, index=index), recovery_gain_pct=5.)
    assert result.iloc[24] == 1
    assert result.iloc[25] == 0


def test_old_weak_averages_distribution_and_structure_do_not_cancel_new_ftd():
    frame = _book_frame(confirm_green=None)
    frame[["SMA50", "SMA200", "EMA21"]] = [100., 110., 105.]
    frame["Market_Structure"] = "down"
    frame["Dist_Count_25"] = 9
    result = _compute_ampel_frame(frame, logic="ibd")
    assert set(result.iloc[7:]["Ampel_Phase"]) == {"gruen"}
    assert result.iloc[7]["Active_Dist_Count"] == 0
    assert result.iloc[8]["Rolling_Dist_Count_25"] == 9
    assert result.iloc[8]["Anchor_Date"] == frame.index[2].date().isoformat()
    assert not result.iloc[8]["Trend_Quality_Confirmed"]


@pytest.mark.parametrize("replace_ftd", [False, True])
def test_subsequent_strength_and_replacement_ftd_keep_new_distribution_events(replace_ftd):
    frame = _book_frame(confirm_green=None)
    frame["Is_Distribution"] = False
    frame.loc[frame.index[8], "Is_Distribution"] = True
    if replace_ftd:
        frame.loc[frame.index[8], ["Low", "Close"]] = [91., 91.4]
    frame.loc[frame.index[9], ["Pct_Change", "Volume"]] = [1.2, 1_400_000]
    result = _compute_ampel_frame(frame, logic="ibd")
    assert result.iloc[9]["Ampel_Phase"] == "gruen"
    assert result.iloc[9]["Active_Dist_Count"] == 1
    assert result.iloc[9]["Distribution_Cycle_Start_Date"] == frame.index[7].date().isoformat()
    expected_ftd = frame.index[9 if replace_ftd else 7].date().isoformat()
    assert result.iloc[9]["Startschuss_Date"] == expected_ftd


def test_intraday_ftd_undercut_is_a_historical_warning_without_loss_of_marks():
    frame = _book_frame(confirm_green=None)
    frame.loc[frame.index[8], "Low"] = 91.4
    result = _compute_ampel_frame(frame, logic="ibd")
    points = [_trend_ampel_point(day, row) for day, row in result.iloc[:9].iterrows()]
    assert points[-1].phase == "gruen"
    assert not points[-1].ftd_negated
    assert points[-1].ftd_intraday_undercut
    assert market._last_cycle_event(points).kind == "ftd_intraday_undercut"
    assert points[-1].floor_mark == points[-2].floor_mark


def test_early_negated_ftd_needs_replacement_even_after_average_recovery():
    frame = _book_frame(confirm_green=None)
    frame.loc[frame.index[8], ["Low", "Close"]] = [91., 91.4]
    frame.loc[frame.index[9]:, "EMA21"] = 90.
    result = _compute_ampel_frame(frame, logic="ibd")
    assert set(result.iloc[8:]["Ampel_Phase"]) == {"gelb_rally_unter_druck"}
    assert result.iloc[8:]["FTD_Negated"].all()
    assert result.iloc[-1]["Anchor_Date"] == frame.index[2].date().isoformat()


def test_quality_loss_does_not_change_market_phase_or_reset_the_risk_high():
    frame = _uptrend_ready_frame()
    frame.loc[frame.index[13], "High"] = 100.
    frame.loc[frame.index[14], "Market_Structure"] = "mixed"
    frame.loc[frame.index[15], ["Low", "Close", "High"]] = [89.8, 90., 90.5]
    result = _compute_ampel_frame(frame, logic="ibd")
    assert result.iloc[13]["Trend_Quality_Confirmed"]
    assert not result.iloc[14]["Trend_Quality_Confirmed"]
    assert result.iloc[14]["Ampel_Phase"] == "gruen"
    assert result.iloc[14]["Uptrend_High"] == 100.
    assert result.iloc[15]["Ampel_Phase"] == "rot"
    assert result.iloc[15]["Phase_Reason_Code"] == "phase_drawdown_10pct"
    assert pd.isna(result.iloc[15]["Anchor_Date"])


def test_early_pressure_recovers_without_ma_order_after_two_qualified_closes():
    frame = _book_frame(confirm_green=None)
    # First reclaim the 21-EMA, then three newly confirmed closes below it.
    frame.loc[frame.index[7:9], "EMA21"] = 90.
    frame.loc[frame.index[9:12], "EMA21"] = 100.
    frame.loc[frame.index[12:14], ["EMA21", "SMA50", "SMA200"]] = [90., 100., 110.]
    result = _compute_ampel_frame(frame, logic="ibd")
    assert result.iloc[11]["Ampel_Phase"] == "gelb_trend_unter_druck"
    assert result.iloc[12]["Ampel_Phase"] == "gelb_trend_unter_druck"
    assert result.iloc[13]["Ampel_Phase"] == "gruen"
    assert not result.iloc[13]["Trend_Quality_Confirmed"]


@pytest.mark.parametrize("close,anchor", [(88., False), (88.6, True)])
def test_gap_down_anchor_uses_true_range_but_keeps_the_actual_daily_low(close, anchor):
    frame = _book_frame(confirm_green=None).iloc[:3].copy()
    frame.loc[frame.index[2], ["Open", "Low", "High", "Close"]] = [87.8, 87.5, close + .1, close]
    computed = add_trend_indicators(frame)
    assert computed.iloc[2]["Closing_Range"] > .5
    result = _compute_ampel_frame(computed, logic="ibd")
    assert (not pd.isna(result.iloc[-1]["Anchor_Date"])) is anchor
    if anchor:
        assert result.iloc[-1]["Floor_Mark"] == 87.5


@pytest.mark.parametrize("change", [0., .1])
def test_powertrend_below_fifty_ends_only_on_a_subsequent_negative_day(change):
    frame = _book_frame(confirm_green=None)
    frame["Consec_EMA21_Above_SMA50"] = 0
    frame["SMA50_Rising_1D"] = False
    frame["Positive_Or_Flat_Day"] = True
    frame.loc[frame.index[13], ["Consec_Low_above_21", "Consec_EMA21_Above_SMA50", "SMA50_Rising_1D"]] = [10, 5, True]
    frame.loc[frame.index[13], ["EMA21", "SMA50"]] = [92., 90.]
    frame.loc[frame.index[14:16], ["EMA21", "SMA50"]] = [89., 90.]
    frame.loc[frame.index[14], "Close"] = frame.iloc[13]["Close"] + change
    frame.loc[frame.index[15], "Close"] = frame.iloc[14]["Close"] - .1
    result = _compute_ampel_frame(frame, logic="ibd")
    assert result.iloc[14]["PowerTrend_Formally_Active"]
    assert not result.iloc[15]["PowerTrend_Formally_Active"]


@lru_cache(maxsize=3)
def _history(name):
    fixture = json.loads((Path(__file__).parents[2] / "fixtures/market/ibd-v7" / f"{name}.json").read_text())
    digest = hashlib.sha256(json.dumps(fixture["bars"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert digest == fixture["bars_sha256"]
    return compute_trend_ampel(fixture["bars"], logic="ibd")


def test_real_nasdaq_ftd_survives_november_twelfth_with_zero_new_distribution():
    points = _history("nasdaq")
    by_date = {point.date: point for point in points}
    for day in ["2026-11-11", "2026-11-12"]:
        point = by_date[day]
        assert point.phase == "gruen"
        assert point.active_dist_count == 0
        assert point.anchor_date == "2026-11-06"
        assert point.startschuss_date == "2026-11-11"
        assert not point.trend_quality_confirmed
    assert not by_date["2026-11-12"].is_distribution
    assert by_date["2026-11-12"].ftd_intraday_undercut
    assert market._last_cycle_event(points).kind == "ftd_intraday_undercut"
    assert market._last_phase_change(points)[0] == "2026-11-11"


@pytest.mark.parametrize("name", ["sp500", "russell2000"])
def test_real_other_indexes_do_not_inherit_the_nasdaq_ftd(name):
    point = _history(name)[-1]
    assert point.phase == "rot"
    assert point.anchor_date == "2026-11-06"
    assert point.startschuss_date is None
    assert point.active_dist_count is None


def test_real_next_session_negates_nasdaq_ftd_without_ending_its_rally():
    directory = Path(__file__).parents[2] / "fixtures/market"
    latest = json.loads((directory / "ibd-v7/latest/last-session-2026-11-13.json").read_text())["indexes"]["^IXIC"]
    history = json.loads((directory / "ibd-v7/nasdaq.json").read_text())
    assert latest["base_bars_sha256"] == history["bars_sha256"]
    revisions = {bar["date"]: bar for bar in latest["revisions"]}
    prefix = [revisions.get(bar["date"], bar) for bar in history["bars"]]
    digest = hashlib.sha256(json.dumps(prefix, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert digest == latest["revised_prefix_sha256"]
    points = compute_trend_ampel(prefix + [latest["bar"]], logic="ibd")
    point = points[-1]
    assert points[-2].phase == "gruen"
    assert not points[-2].is_distribution
    assert point.date == "2026-11-13"
    assert point.phase == "gelb_rally_unter_druck"
    assert point.ftd_negated
    assert point.close < point.startschuss_low
    assert point.low >= point.floor_mark
    assert point.anchor_date == "2026-11-06"
    assert point.startschuss_date == "2026-11-11"
    assert point.active_dist_count == 0
    assert market._last_cycle_event(points).kind == "ftd_negated"


def test_real_history_api_serialization_keeps_status_quality_counters_and_versions_separate(monkeypatch):
    points = _history("nasdaq")
    trend = market._trend_ampel_from_points(points, ticker="^IXIC")
    assert trend.market_status == "confirmed_uptrend"
    assert trend.phase == "gruen"
    assert trend.trend_quality.confirmed is False
    assert trend.active_dist_count == 0
    assert trend.ruleset_version == AMPEL_RULESET_VERSION
    assert trend.powertrend_ruleset_version == POWER_TREND_RULESET_VERSION
    overview = MarketOverviewResponse(as_of=points[-1].date, as_of_time="", source="database", data_status="fresh",
        phase="gruen", phase_label=trend.phase_label, action="", warning_count=0, breadth_mode="wachsam", volatility_regime="", kpis=[])
    api = market.build_market_ampel_response(ticker="^IXIC", name="Nasdaq Composite", points=points, days=30,
        price_ticker="^IXIC", overview=overview, volatility=market._empty_volatility(), intermarket=[],
        rotation_groups=[], defensive_lead=None, defensive_spread_pct=None, logic="ibd")
    data = api.model_dump(mode="json")
    assert data["phase_info"]["label"] == trend.phase_label
    assert data["ruleset_version"] == trend.ruleset_version
    assert data["cycle"]["active_dist_count"] == data["active_dist_count"] == 0
    assert data["trend_quality"] == trend.trend_quality.model_dump(mode="json")
    assert data["cycle_events"][-1]["kind"] == "ftd_intraday_undercut"
    assert data["powertrend"]["ruleset_version"] == POWER_TREND_RULESET_VERSION
    # A live chart quote must not leak into the confirmed journal/exports.
    from app.services import trade_journal
    api.confirmed_as_of = api.as_of
    api.chart_points.append(api.chart_points[-1].model_copy(update={"date": "2026-11-13", "close": 40000.}))
    monkeypatch.setattr(trade_journal, "get_market_ampel", lambda **_: api)
    monkeypatch.setattr(trade_journal, "get_market_overview", lambda **_: overview)
    snapshot = trade_journal._market_snapshot()["ampel"]
    assert snapshot["as_of"] == "2026-11-12"
    assert snapshot["ma_behavior"]["close"] == points[-1].close
    assert snapshot["trend_quality"] == data["trend_quality"]
    assert snapshot["active_dist_count"] == 0
    assert snapshot["ruleset_version"] == AMPEL_RULESET_VERSION
