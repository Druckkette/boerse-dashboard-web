from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.data_sources.finra_margin import latest_margin_debt_from_frame
from app.domain.market.ampel import TrendAmpelBar, TrendAmpelPoint, compute_trend_ampel
from app.domain.market.constants import MARKET_CORE_PRICE_TICKERS
from app.domain.market.equal_weight_breadth import compute_equal_weight_breadth_status
from app.domain.market.margin_debt import evaluate_margin_debt
from app.domain.market.volatility import compute_volatility_dashboard, summarize_volatility_points
from app.repositories.market import MarketOhlcvPoint, MarketPricePoint
from app.services.market import (
    _breadth_metadata_with_legacy_fallback,
    build_market_snapshot,
    compute_breadth_series,
    compute_sector_ranking,
    get_breadth,
)


def test_compute_breadth_series_is_reproducible() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _series("AAA", start, [100 + index * 0.5 for index in range(220)]),
        "BBB": _series("BBB", start, [200 - index * 0.3 for index in range(220)]),
        "CCC": _series("CCC", start, [50 + index * 0.12 for index in range(220)]),
    }

    points = compute_breadth_series(series, universe="test_universe", universe_size=3)

    assert len(points) == 220
    latest = points[-1]
    assert latest.date == start + timedelta(days=219)
    assert latest.advancers == 2
    assert latest.decliners == 1
    assert latest.coverage_ratio == pytest.approx(1.0)
    assert latest.pct_above_50sma == pytest.approx(2 / 3 * 100)
    assert latest.pct_above_200sma == pytest.approx(2 / 3 * 100)
    # Streamlit computes McClellan from ratio-adjusted net advances (RANA).
    # With a perfectly constant 2:1 advance/decline mix, both EMAs converge to
    # the same value and the oscillator is neutral.
    assert latest.mcclellan == pytest.approx(0.0)


def test_breadth_coverage_tracks_the_actual_daily_sample() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _series("AAA", start, [100 + index for index in range(80)]),
        "BBB": _series("BBB", start, [200 - index for index in range(79)]),
        "CCC": _series("CCC", start, [50 + index * 0.5 for index in range(80)]),
    }

    latest = compute_breadth_series(series, universe="test_universe", universe_size=3)[-1]

    assert latest.loaded_universe == 3
    assert latest.covered_count == 2
    assert latest.coverage_ratio == pytest.approx(2 / 3)


def test_breadth_response_exposes_streamlit_coverage_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    start = date(2025, 1, 2)
    rows = [
        SimpleNamespace(
            date=start + timedelta(days=index),
            advancers=1,
            decliners=1,
            ad_line=float(index),
            mcclellan=0.0,
            pct_above_50sma=50.0,
            pct_above_200sma=25.0,
            new_highs=1,
            new_lows=0,
            metadata_json={},
        )
        for index in range(24)
    ]
    rows[-1].metadata_json = {
        "coverage_ratio": 1.0,
        "universe_size": 3,
        "loaded_universe": 3,
        "daily_covered_count": 2,
        "covered_count": 2,
        "valid_for_50sma": 2,
        "valid_for_200sma": 1,
        "nhnl_uses_intraday": True,
    }
    monkeypatch.setattr("app.services.market.market_repository.list_breadth_daily", lambda **_kwargs: rows)

    response = get_breadth("test_universe", limit=24)

    assert response.coverage_ratio == pytest.approx(1.0)
    assert response.loaded_universe == 3
    assert response.requested_universe == 3
    assert response.daily_covered_count == 2
    assert response.valid_for_50sma == 2
    assert response.valid_for_200sma == 1
    assert response.nhnl_uses_intraday is True
    assert "3/3" in response.message
    assert "letzter Tag 2" in response.message


def test_legacy_coverage_fallback_does_not_overwrite_an_explicit_zero() -> None:
    rows = [
        SimpleNamespace(
            metadata_json={
                "coverage_ratio": 0.0,
                "universe_size": 5000,
                "loaded_universe": 5000,
                "covered_count": 0,
            }
        )
    ]

    metadata = _breadth_metadata_with_legacy_fallback(rows)

    assert metadata["coverage_ratio"] == 0.0


def test_breadth_uses_streamlit_rana_and_intraday_new_high_low_rules() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _ohlcv_series("AAA", start, [100 + index for index in range(253)]),
        "BBB": _ohlcv_series("BBB", start, [400 - index for index in range(253)]),
        "CCC": _ohlcv_series("CCC", start, [50 for _index in range(253)]),
    }

    points = compute_breadth_series(series, universe="test_universe", universe_size=3)
    latest = points[-1]

    assert latest.advancers == 1
    assert latest.decliners == 1
    assert latest.mcclellan == pytest.approx(0.0)
    assert (points[-2].new_highs, points[-2].new_lows) == (0, 0)
    assert latest.new_highs == 1
    assert latest.new_lows == 1


def test_breadth_tracks_up_down_volume_ratio() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _ohlcv_series("AAA", start, [100, 101, 102], volume=2_000_000),
        "BBB": _ohlcv_series("BBB", start, [100, 99, 98], volume=1_000_000),
        "CCC": _ohlcv_series("CCC", start, [100, 100, 100], volume=3_000_000),
    }

    latest = compute_breadth_series(series, universe="test_universe", universe_size=3)[-1]

    assert latest.up_volume == pytest.approx(2_000_000)
    assert latest.down_volume == pytest.approx(1_000_000)
    assert latest.up_down_volume_ratio == pytest.approx(2.0)


def test_breadth_does_not_invent_ratio_without_down_volume() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _ohlcv_series("AAA", start, [100, 101, 102], volume=2_000_000),
        "BBB": _ohlcv_series("BBB", start, [100, 101, 102], volume=1_000_000),
    }

    latest = compute_breadth_series(series, universe="test_universe", universe_size=2)[-1]

    assert latest.up_volume == pytest.approx(3_000_000)
    assert latest.down_volume is None
    assert latest.up_down_volume_ratio is None


def test_market_snapshot_classifies_constructive_breadth() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _series("AAA", start, [100 + index * 0.5 for index in range(220)]),
        "BBB": _series("BBB", start, [80 + index * 0.4 for index in range(220)]),
        "CCC": _series("CCC", start, [50 + index * 0.3 for index in range(220)]),
    }

    latest = compute_breadth_series(series, universe="test_universe", universe_size=3)[-1]
    equal_weight_status = compute_equal_weight_breadth_status(
        {
            "RSP": _ohlcv_series("RSP", start, [100.0] * 252 + [97.0, 97.0, 97.0]),
            "QQEW": _ohlcv_series("QQEW", start, [100.0] * 252 + [97.0, 97.0, 97.0]),
        }
    )
    snapshot = build_market_snapshot(latest, equal_weight_breadth_summary=equal_weight_status.to_dict())

    assert snapshot.ampel_phase == "gruen"
    assert snapshot.breadth_mode == "rueckenwind"
    assert snapshot.warning_count == 0
    assert snapshot.metrics_json["coverage_ratio"] == pytest.approx(1.0)
    assert snapshot.metrics_json["kpis"][0]["label"] == "Aktien > 50-SMA"
    assert snapshot.metrics_json["kpis"][0]["detail"] == "Anteil Universe, nicht SPY-Abstand"
    assert snapshot.metrics_json["kpis"][-1]["label"] == "Marktbreite EW-Indizes"
    assert snapshot.metrics_json["equal_weight_breadth"]["tickers"] == ["RSP", "QQEW"]


def test_equal_weight_breadth_requires_three_confirmed_trading_days() -> None:
    start = date(2025, 1, 2)
    series = {
        "RSP": _ohlcv_series("RSP", start, [100.0] * 260 + [90.0, 90.0]),
        "QQEW": _ohlcv_series("QQEW", start, [100.0] * 260 + [90.0, 90.0]),
    }

    status = compute_equal_weight_breadth_status(series)

    assert status.mode == "rueckenwind"
    assert status.candidate_mode == "schutz"
    assert status.candidate_streak == 2


def test_equal_weight_breadth_switches_after_three_confirmed_trading_days() -> None:
    start = date(2025, 1, 2)
    series = {
        "RSP": _ohlcv_series("RSP", start, [100.0] * 260 + [90.0, 90.0, 90.0]),
        "QQEW": _ohlcv_series("QQEW", start, [100.0] * 260 + [90.0, 90.0, 90.0]),
    }

    status = compute_equal_weight_breadth_status(series)

    assert status.mode == "schutz"
    assert status.candidate_mode == "schutz"
    assert status.candidate_streak == 3


def test_equal_weight_breadth_classifies_watchful_range() -> None:
    start = date(2025, 1, 2)
    series = {
        "RSP": _ohlcv_series("RSP", start, [100.0] * 252 + [95.0, 95.0, 95.0]),
        "QQEW": _ohlcv_series("QQEW", start, [100.0] * 252 + [94.0, 94.0, 94.0]),
    }

    status = compute_equal_weight_breadth_status(series)

    assert status.mode == "wachsam"
    assert status.worst_drawdown_pct == pytest.approx(6.47)


def test_volatility_dashboard_detects_confirmed_risk_off() -> None:
    start = date(2025, 1, 2)
    series = {
        "SPY": _series("SPY", start, [400 + index * 0.1 for index in range(280)]),
        "^VIX": _series("^VIX", start, [14] * 250 + [14 + index * 0.8 for index in range(30)]),
        "VXX": _series("VXX", start, [10] * 250 + [10 + index * 0.45 for index in range(30)]),
    }

    points = compute_volatility_dashboard(series, limit=60)
    summary = summarize_volatility_points(points)

    assert points
    assert points[-1].vix_sma10 is not None
    assert points[-1].vix_ema21 is not None
    assert points[-1].vxx_ema21 is not None
    assert points[-1].vix_regime == "Stress"
    assert points[-1].vxx_stress_confirmation is True
    assert points[-1].vol_regime == "Risk Off bestätigt"
    assert summary["regime"] == "Risk Off bestätigt"


def test_volatility_dashboard_detects_vxx_relaxation_below_falling_ema21() -> None:
    start = date(2025, 1, 2)
    series = {
        "SPY": _series("SPY", start, [400 + index * 0.1 for index in range(280)]),
        "^VIX": _series("^VIX", start, [14] * 280),
        "VXX": _series("VXX", start, [30] * 230 + [30 - index * 0.12 for index in range(50)]),
    }

    points = compute_volatility_dashboard(series, limit=60)
    summary = summarize_volatility_points(points)
    vxx_card = next(card for card in summary["status_cards"] if card["title"] == "VXX Trend")

    assert points[-1].vxx_carry_decay is True
    assert points[-1].vxx_state == "Entspannt"
    assert vxx_card["status"] == "Entspannt"
    assert vxx_card["tone"] == "good"


def test_volatility_dashboard_keeps_neutral_vix_neutral() -> None:
    start = date(2025, 1, 2)
    series = {
        "SPY": _series("SPY", start, [400 + index * 0.1 for index in range(280)]),
        "^VIX": _series("^VIX", start, [17] * 280),
        "VXX": _series("VXX", start, [10] * 280),
    }

    points = compute_volatility_dashboard(series, limit=60)
    summary = summarize_volatility_points(points)
    vix_card = next(card for card in summary["status_cards"] if card["title"] == "VIX Regime")

    assert points[-1].vix_regime == "Neutral"
    assert points[-1].vix_panic_overextension is False
    assert vix_card["status"] == "Neutral"
    assert vix_card["tone"] == "neutral"


def test_volatility_dashboard_does_not_forward_fill_stale_vix_and_vxx_forever() -> None:
    start = date(2025, 1, 2)
    series = {
        "SPY": _series("SPY", start, [400 + index * 0.1 for index in range(280)]),
        "^VIX": _series("^VIX", start, [17] * 270),
        "VXX": _series("VXX", start, [10] * 270),
    }

    latest = compute_volatility_dashboard(series, limit=1)[-1]

    assert latest.vix_close is None
    assert latest.vix_regime == "n/a"
    assert latest.vxx_close is None
    assert latest.vxx_state == "n/a"


def test_volatility_dashboard_reports_vix_panic_overextension_above_10sma() -> None:
    start = date(2025, 1, 2)
    vix_values = [18] * 260 + [13.5] * 9 + [17]
    series = {
        "SPY": _series("SPY", start, [400 + index * 0.1 for index in range(270)]),
        "^VIX": _series("^VIX", start, vix_values),
        "VXX": _series("VXX", start, [10] * 270),
    }

    points = compute_volatility_dashboard(series, limit=60)
    summary = summarize_volatility_points(points)
    overextension_card = next(card for card in summary["status_cards"] if card["title"] == "VIX Überdehnung")

    assert points[-1].vix_regime == "Neutral"
    assert points[-1].vix_pct_above_sma10 is not None
    assert points[-1].vix_pct_above_sma10 > 20
    assert points[-1].vix_panic_overextension is True
    assert overextension_card["status"] == "Überdehnt"
    assert overextension_card["tone"] == "warning"
    assert "Gegenbewegung" in overextension_card["detail"]


def test_margin_debt_ratio_warns_above_55_percent() -> None:
    snapshot = evaluate_margin_debt(
        as_of="2026-04",
        debit_balance=1_300,
        free_credit_cash=600,
        free_credit_margin=400,
    )

    assert snapshot.margin_debt_ratio_pct == pytest.approx(56.52)
    assert snapshot.warning_active is True
    assert snapshot.status == "Warnsignal"


def test_finra_margin_parser_uses_latest_month_even_when_sheet_is_descending() -> None:
    import pandas as pd

    frame = pd.DataFrame(
        [
            {
                "Year-Month": "2026-05",
                "Debit Balances in Customers' Securities Margin Accounts": 1_400,
                "Free Credit Balances in Customers' Cash Accounts": 200,
                "Free Credit Balances in Customers' Securities Margin Accounts": 300,
            },
            {
                "Year-Month": "1997-01",
                "Debit Balances in Customers' Securities Margin Accounts": 100,
                "Free Credit Balances in Customers' Cash Accounts": 100,
                "Free Credit Balances in Customers' Securities Margin Accounts": 0,
            },
        ]
    )

    snapshot = latest_margin_debt_from_frame(frame)

    assert snapshot.as_of == "2026-05"
    assert snapshot.margin_debt_ratio_pct == pytest.approx(73.68)


def test_market_snapshot_includes_volatility_warning() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _series("AAA", start, [100 + index * 0.5 for index in range(220)]),
        "BBB": _series("BBB", start, [80 + index * 0.4 for index in range(220)]),
        "CCC": _series("CCC", start, [50 + index * 0.3 for index in range(220)]),
    }
    volatility_summary = {
        "regime": "Risk Off bestätigt",
        "status_cards": [
            {"title": "Vol Regime", "status": "Risk Off bestätigt", "detail": "VIX und VXX ziehen an", "tone": "bad"}
        ],
    }

    latest = compute_breadth_series(series, universe="test_universe", universe_size=3)[-1]
    snapshot = build_market_snapshot(latest, volatility_summary=volatility_summary)

    assert snapshot.warning_count == 1
    assert snapshot.volatility_regime == "Risk Off bestätigt"
    assert snapshot.metrics_json["volatility"]["regime"] == "Risk Off bestätigt"
    assert any(item["label"] == "Vol Regime" for item in snapshot.metrics_json["kpis"])


def test_market_snapshot_uses_trend_ampel_when_available() -> None:
    start = date(2025, 1, 2)
    series = {
        "AAA": _series("AAA", start, [100 + index * 0.5 for index in range(220)]),
        "BBB": _series("BBB", start, [80 + index * 0.4 for index in range(220)]),
        "CCC": _series("CCC", start, [50 + index * 0.3 for index in range(220)]),
    }
    trend_point = TrendAmpelPoint(
        date="2025-08-12",
        phase="aufwaertstrend",
        logic="current",
        close=550.0,
        ema21=532.0,
        sma50=510.0,
        sma200=470.0,
        pct_change=1.2,
        closing_range=0.82,
        dist_count_25=1,
        anchor_date="2025-07-18",
        floor_mark=498.5,
        startschuss_low=515.2,
        startschuss_bonus=True,
    )

    latest = compute_breadth_series(series, universe="test_universe", universe_size=3)[-1]
    snapshot = build_market_snapshot(latest, trend_point=trend_point, trend_ticker="SPY")

    assert snapshot.ampel_phase == "aufwaertstrend"
    assert snapshot.metrics_json["breadth_phase"] == "gruen"
    assert snapshot.metrics_json["trend_ampel"]["ticker"] == "SPY"
    assert snapshot.metrics_json["trend_ampel"]["phase_label"] == "Aufwärtstrend"
    assert "Trend-Ampel Aufwärtstrend" in snapshot.metrics_json["action"]


def test_trend_ampel_exposes_streamlit_market_indicators() -> None:
    start = date(2025, 1, 2)
    bars = [
        TrendAmpelBar(
            date=start + timedelta(days=index),
            open=100 + index * 0.25,
            high=101 + index * 0.25,
            low=99 + index * 0.25,
            close=100 + index * 0.25,
            volume=1_000_000 + index * 100,
        )
        for index in range(260)
    ]

    latest = compute_trend_ampel(bars)[-1]

    assert latest.sma10 is not None
    assert latest.sma50 is not None
    assert latest.sma200 is not None
    assert latest.dist_50sma_pct is not None
    assert latest.dist_200sma_pct is not None
    assert latest.dist_52w_pct is not None
    assert latest.ma_order is True
    assert latest.neg_reversals_10d == 0
    assert latest.low_cr_5d == 0


def test_trend_ampel_uses_streamlit_up_volume_warning_rule() -> None:
    start = date(2025, 1, 2)
    bars = [
        TrendAmpelBar(
            date=start + timedelta(days=index),
            open=100 + index * 0.25,
            high=101 + index * 0.25,
            low=99 + index * 0.25,
            close=100 + index * 0.25,
            volume=1_000_000 + index * 100,
        )
        for index in range(254)
    ]
    last_volumes = [1_000_000, 900_000, 950_000, 800_000, 780_000, 760_000]
    for offset, volume in enumerate(last_volumes, start=254):
        bars.append(
            TrendAmpelBar(
                date=start + timedelta(days=offset),
                open=100 + offset * 0.25,
                high=101 + offset * 0.25,
                low=99 + offset * 0.25,
                close=100 + offset * 0.25,
                volume=volume,
            )
        )

    points = compute_trend_ampel(bars)
    latest = points[-1]

    assert latest.close and points[-6].close and latest.close > points[-6].close
    assert latest.up_vol_declining is True


def test_distribution_days_are_removed_after_six_percent_recovery() -> None:
    start = date(2025, 1, 2)
    bars = [
        TrendAmpelBar(
            date=start + timedelta(days=index),
            open=100 + index * 0.2,
            high=101 + index * 0.2,
            low=99 + index * 0.2,
            close=100 + index * 0.2,
            volume=1_000_000,
        )
        for index in range(220)
    ]
    bars.extend(
        [
            TrendAmpelBar(
                date=start + timedelta(days=220),
                open=144.0,
                high=145.0,
                low=129.0,
                close=130.0,
                volume=1_800_000,
            ),
            TrendAmpelBar(
                date=start + timedelta(days=221),
                open=130.0,
                high=140.0,
                low=129.5,
                close=138.0,
                volume=1_100_000,
            ),
        ]
    )
    bars.extend(
        TrendAmpelBar(
            date=start + timedelta(days=index),
            open=138 + (index - 221) * 0.4,
            high=139 + (index - 221) * 0.4,
            low=137 + (index - 221) * 0.4,
            close=138 + (index - 221) * 0.4,
            volume=1_000_000,
        )
        for index in range(222, 232)
    )

    points = compute_trend_ampel(bars)

    assert points[220].is_distribution is True
    assert points[-1].dist_count_25 == 0


def test_market_core_price_tickers_include_streamlit_indexes() -> None:
    assert {"^GSPC", "^IXIC", "^DJI", "^RUT", "RSP", "QQEW"}.issubset(MARKET_CORE_PRICE_TICKERS)


def test_volatility_dashboard_returns_empty_without_benchmark() -> None:
    start = date(2025, 1, 2)
    series = {"^VIX": _series("^VIX", start, [14 + index * 0.1 for index in range(80)])}

    points = compute_volatility_dashboard(series)

    assert points == []


def test_sector_ranking_orders_latest_daily_return() -> None:
    start = date(2025, 1, 2)
    series = {
        "XLK": _series("XLK", start, [100, 101, 104, 108, 115]),
        "XLP": _series("XLP", start, [100, 101, 101.5, 102, 102.2]),
        "XLE": _series("XLE", start, [100, 98, 96, 94, 90]),
    }

    rows, history = compute_sector_ranking(series, mode="daily", periods=4)

    assert rows[0].ticker == "XLK"
    assert rows[0].rank == 1
    assert rows[-1].ticker == "XLE"
    assert rows[0].return_5d_pct is None
    assert {point.ticker for point in history} == {"XLK", "XLP", "XLE"}


def _series(ticker: str, start: date, closes: list[float]) -> list[MarketPricePoint]:
    return [
        MarketPricePoint(ticker=ticker, date=start + timedelta(days=index), close=close)
        for index, close in enumerate(closes)
    ]


def _ohlcv_series(
    ticker: str,
    start: date,
    closes: list[float],
    *,
    volume: float = 1_000_000,
) -> list[MarketOhlcvPoint]:
    return [
        MarketOhlcvPoint(
            ticker=ticker,
            date=start + timedelta(days=index),
            open=close,
            high=close + 0.5,
            low=close - 0.5,
            close=close,
            volume=volume,
        )
        for index, close in enumerate(closes)
    ]


def test_smart_breadth_skips_unconfirmed_closing_bars(monkeypatch):
    from datetime import UTC, datetime
    from app.services import market

    close = datetime(2026, 11, 6, 21, tzinfo=UTC)
    prior = MarketOhlcvPoint("AAA", date(2026, 11, 5), 10, 11, 9, 10, 100)
    intraday = MarketOhlcvPoint("AAA", close.date(), 11, 12, 10, 11, 100, close - timedelta(minutes=5))
    monkeypatch.setattr(market, "expected_us_market_session", lambda now=None: SimpleNamespace(
        date=close.date(), phase="closed", close_at=close,
    ))
    monkeypatch.setattr(market.market_repository, "load_cached_ohlcv_for_tickers",
                        lambda *args, **kwargs: {"AAA": [prior, intraday]})
    monkeypatch.setattr(market.market_repository, "upsert_breadth_daily", lambda rows: pytest.fail("Incomplete data written"))

    from app.repositories import universes
    official = ["AAA"] + [f"T{i}" for i in range(349)]
    monkeypatch.setattr(universes, "list_universe_tickers", lambda *a, **kw: official)
    subset = market.refresh_market_breadth(tickers=["AAA"], require_current_session=True)
    assert subset["skipped"] and "vollständige" in subset["reason"]
    result = market.refresh_market_breadth(tickers=official, require_current_session=True)
    assert result["skipped"] is True
    assert "0/350" in result["reason"] and "AAA" in result["retry_candidates"]


def test_intraday_breadth_expires_with_the_quotes_that_supported_publication():
    from datetime import UTC, datetime
    from app.services.freshness import breadth_snapshot_is_current, required_quote_fetch
    from app.services.market_calendar import expected_us_market_session

    observed = datetime(2026, 11, 6, 16, tzinfo=UTC)
    session = expected_us_market_session(observed)
    oldest_required_quote = observed - timedelta(minutes=10)
    metadata = {"session_phase": "intraday", "observed_at": observed.isoformat(),
                "quote_cutoff": oldest_required_quote.isoformat()}
    assert session.phase == "intraday"
    assert required_quote_fetch(session, now=observed) == observed - timedelta(hours=1)
    assert breadth_snapshot_is_current(session.date, metadata, session, observed)
    assert not breadth_snapshot_is_current(session.date, metadata, session, observed + timedelta(minutes=51))
    closed = expected_us_market_session(session.close_at)
    assert not breadth_snapshot_is_current(session.date, metadata, closed, session.close_at)


def test_invalid_range_leaves_close_based_breadth_intact_and_expires():
    from dataclasses import replace
    bars = _ohlcv_series("TEST", date(2025,1,1), [100+i for i in range(254)])
    bars[0] = replace(bars[0], ohlc_complete=False)
    points = compute_breadth_series({"TEST": bars}, universe="test", universe_size=1)
    assert points[-2].advancers == 1 and points[-2].pct_above_200sma == 100
    assert points[-2].valid_for_nhnl == points[-2].new_highs == 0
    assert points[-1].valid_for_nhnl == points[-1].new_highs == 1
    bars[-1] = replace(bars[-1], ohlc_complete=False)
    last = compute_breadth_series({"TEST": bars}, universe="test", universe_size=1)[-1]
    assert last.advancers == 1 and last.new_highs == last.valid_for_nhnl == 0


def test_moving_extremes_match_independent_windows_with_ties_and_gaps():
    from random import Random
    from dataclasses import replace
    rng = Random(31)
    series = {}
    for i in range(4):
        symbol = f"X{i}"
        bars = _ohlcv_series(symbol, date(2024,1,1), [rng.randint(40,400) for _ in range(840)])
        bars[300+i] = replace(bars[300+i], ohlc_complete=False)
        series[symbol] = bars
    results = compute_breadth_series(series, universe="test", universe_size=4)
    for t, point in enumerate(results):
        eligible = [bars for bars in series.values() if t >= 252 and all(x.ohlc_complete for x in bars[t-252:t+1])]
        assert point.valid_for_nhnl == len(eligible)
        assert point.new_highs == sum(bars[t].high > max(x.high for x in bars[t-252:t]) for bars in eligible)
        assert point.new_lows == sum(bars[t].low < min(x.low for x in bars[t-252:t]) for bars in eligible)


def test_volatility_flags_stay_boolean_across_gaps_and_optional_columns():
    import pandas as pd
    from app.domain.market.volatility import _build_dashboard
    index = pd.date_range("2026-01-05",periods=6)
    spx = pd.DataFrame({"Close": range(100,106)}, index=index)
    vix = pd.DataFrame({"Close": 32, "Is_Panic": True, "Ret_5d": .1, "PctRank252": .95}, index=index)
    vxx = pd.DataFrame({"Close": [44,45], "Stress_Confirmation": [True,False], "Ret_5d": [.2,.1]}, index=index[:2])
    frame = _build_dashboard(spx,vix,vxx)
    assert frame["VXX_Stress_Confirmation"].dtype == bool
    assert frame["Vol_Regime"].tolist() == ["Risk Off bestätigt"] + ["Kurzer Volatilitätsschock"] * 5
    assert not frame["VXX_Carry_Decay"].any()
