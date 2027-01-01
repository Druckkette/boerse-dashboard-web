from __future__ import annotations

from datetime import date

import pytest

from app.data_sources.yfinance_client import FetchedPriceBar
from app.services import prices as prices_service
from app.services.market_calendar import ExpectedMarketSession


@pytest.fixture(autouse=True)
def no_report_database(monkeypatch):
    monkeypatch.setattr(prices_service.refresh_work, "wake_price_dependents", lambda tickers: {"beta": 0, "assessment": 0})


def test_price_batch_wakes_only_report_work_with_changed_revision(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(prices_service, "_refresh_price_cache_chunk", lambda symbols, **kwargs: [
        {"ticker": "AAA", "records_written": 2, "price_revision_changed": True},
        {"ticker": "BBB", "records_written": 2, "price_revision_changed": False},
    ])
    monkeypatch.setattr(prices_service.refresh_work, "wake_price_dependents", lambda tickers: calls.append(tickers) or {"beta": 1, "assessment": 0})

    prices_service.refresh_price_cache_for_symbols([
        prices_service.PriceRefreshSymbol("AAA"), prices_service.PriceRefreshSymbol("BBB")
    ])

    assert calls == [["AAA"]]


def test_missing_price_history_does_not_generate_synthetic_market_data(monkeypatch) -> None:
    monkeypatch.setattr(prices_service, "list_price_bars", lambda *args, **kwargs: [])
    monkeypatch.setattr(prices_service, "get_price_cache_metadata", lambda *args, **kwargs: None)

    result = prices_service.get_price_history("MISSING", range_key="1y")

    assert result.source == "missing"
    assert result.data_status == "missing"
    assert result.points == []
    assert result.last_close is None


def test_full_batch_passes_overlap_to_writer(monkeypatch) -> None:
    monkeypatch.setattr(prices_service, "write_price_bars", lambda ticker, bars, **kwargs: (len(bars), bool(bars)))
    monkeypatch.setattr(
        prices_service,
        "fetch_daily_price_bars_batch",
        lambda symbols, **kwargs: {symbol: [_bar(date(2026, 9, 22))] for symbol in symbols},
    )

    result = prices_service.refresh_price_cache_for_symbols(
        [prices_service.PriceRefreshSymbol(ticker="AHLPD", yahoo_symbol="AHL-PD")],
        range_key="1y",
        incremental=False,
        overlap_days=5,
    )

    assert result[0]["ok"] is True
    assert result[0]["ticker"] == "AHLPD"
    assert result[0]["yahoo_symbol"] == "AHL-PD"
    assert result[0]["overlap_days"] == 5


def test_new_split_refuses_to_write_incremental_prices_without_complete_repair(monkeypatch) -> None:
    from dataclasses import replace
    from app.services import chart_price_repair

    day = date(2026, 9, 11)
    split = replace(_bar(day), stock_split=0.0125)
    monkeypatch.setattr(prices_service, "list_instrument_metadata", lambda tickers: {})
    monkeypatch.setattr(prices_service, "get_latest_price_bar_date", lambda ticker: day)
    monkeypatch.setattr(prices_service, "fetch_daily_price_bars", lambda *args, **kwargs: [split])
    monkeypatch.setattr(prices_service, "write_price_bars", lambda *args, **kwargs: pytest.fail("partial split write"))
    calls = []

    def incomplete(*args, **kwargs):
        calls.append(kwargs)
        return {"records_written": 0, "reason_code": "insufficient_fresh_history", "message": "incomplete"}

    monkeypatch.setattr(chart_price_repair, "repair_chart_history", incomplete)
    result = prices_service.refresh_price_cache_for_ticker("GOSS", incremental=True)
    assert not result["ok"] and result["fetch_mode"] == "split_repair"
    assert calls[0]["expected_splits"] == {day.isoformat(): 0.0125}


def test_incremental_batch_keeps_cached_symbols_incremental_when_missing_symbol_is_present(monkeypatch) -> None:
    latest_dates = {"AAA": date(2026, 6, 17), "BBB": None}
    fetch_calls: list[dict] = []

    monkeypatch.setattr(prices_service, "get_latest_price_bar_dates", lambda tickers: {t: latest_dates[t] for t in tickers})
    monkeypatch.setattr(prices_service, "write_price_bars", lambda ticker, bars, **kwargs: (len(bars), bool(bars)))

    def fake_fetch_batch(symbols: list[str], *, period: str, start: date | None = None, timeout: int = 15):
        fetch_calls.append({"symbols": symbols, "period": period, "start": start, "timeout": timeout})
        bar_date = start or date(2026, 1, 2)
        return {symbol: [_bar(bar_date)] for symbol in symbols}

    monkeypatch.setattr(prices_service, "fetch_daily_price_bars_batch", fake_fetch_batch)

    result = prices_service.refresh_price_cache_for_symbols(
        [
            prices_service.PriceRefreshSymbol(ticker="AAA", yahoo_symbol="AAA"),
            prices_service.PriceRefreshSymbol(ticker="BBB", yahoo_symbol="BBB"),
        ],
        range_key="6m",
        incremental=True,
        timeout=11,
        batch_size=50,
    )

    assert fetch_calls == [
        {"symbols": ["AAA"], "period": "1y", "start": date(2026, 6, 16), "timeout": 11},
        {"symbols": ["BBB"], "period": "1y", "start": None, "timeout": 11},
    ]
    assert result[0]["ticker"] == "AAA"
    assert result[0]["fetch_mode"] == "incremental"
    assert result[0]["incremental_start_date"] == "2026-06-16"
    assert result[0]["overlap_days"] == 1
    assert result[1]["ticker"] == "BBB"
    assert result[1]["fetch_mode"] == "range"
    assert result[1]["incremental_start_date"] is None


def test_incremental_batch_groups_symbols_with_same_start_date(monkeypatch) -> None:
    latest_dates = {"AAA": date(2026, 6, 17), "MSFT": date(2026, 6, 17)}
    fetch_calls: list[dict] = []

    monkeypatch.setattr(prices_service, "get_latest_price_bar_dates", lambda tickers: {t: latest_dates[t] for t in tickers})
    monkeypatch.setattr(prices_service, "write_price_bars", lambda ticker, bars, **kwargs: (len(bars), bool(bars)))

    def fake_fetch_batch(symbols: list[str], *, period: str, start: date | None = None, timeout: int = 15):
        fetch_calls.append({"symbols": symbols, "period": period, "start": start})
        return {symbol: [_bar(start or date(2026, 1, 2))] for symbol in symbols}

    monkeypatch.setattr(prices_service, "fetch_daily_price_bars_batch", fake_fetch_batch)

    result = prices_service.refresh_price_cache_for_symbols(
        [
            prices_service.PriceRefreshSymbol(ticker="AAA", yahoo_symbol="AAA"),
            prices_service.PriceRefreshSymbol(ticker="MSFT", yahoo_symbol="MSFT"),
        ],
        range_key="6m",
        incremental=True,
        batch_size=50,
    )

    assert fetch_calls == [{"symbols": ["AAA", "MSFT"], "period": "1y", "start": date(2026, 6, 16)}]
    assert [item["fetch_mode"] for item in result] == ["incremental", "incremental"]


def test_incremental_batch_allows_repair_overlap_override(monkeypatch) -> None:
    latest_dates = {"AAA": date(2026, 6, 17)}
    fetch_calls: list[dict] = []

    monkeypatch.setattr(prices_service, "get_latest_price_bar_dates", lambda tickers: {t: latest_dates[t] for t in tickers})
    monkeypatch.setattr(prices_service, "write_price_bars", lambda ticker, bars, **kwargs: (len(bars), bool(bars)))

    def fake_fetch_batch(symbols: list[str], *, period: str, start: date | None = None, timeout: int = 15):
        fetch_calls.append({"symbols": symbols, "period": period, "start": start})
        return {symbol: [_bar(start or date(2026, 1, 2))] for symbol in symbols}

    monkeypatch.setattr(prices_service, "fetch_daily_price_bars_batch", fake_fetch_batch)

    result = prices_service.refresh_price_cache_for_symbols(
        [prices_service.PriceRefreshSymbol(ticker="AAA", yahoo_symbol="AAA")],
        range_key="6m",
        incremental=True,
        batch_size=50,
        overlap_days=5,
    )

    assert fetch_calls == [{"symbols": ["AAA"], "period": "1y", "start": date(2026, 6, 12)}]
    assert result[0]["overlap_days"] == 5


def test_empty_price_response_fails_when_cached_bar_is_stale(monkeypatch) -> None:
    monkeypatch.setattr(prices_service, "get_latest_price_bar_dates", lambda tickers: {t: date(2026, 6, 12) for t in tickers})
    monkeypatch.setattr(prices_service, "write_price_bars", lambda ticker, bars, **kwargs: (0, False))
    monkeypatch.setattr(
        prices_service,
        "fetch_daily_price_bars_batch",
        lambda symbols, **kwargs: {symbol: [] for symbol in symbols},
    )
    monkeypatch.setattr(
        prices_service,
        "expected_us_market_session",
        lambda: ExpectedMarketSession(date=date(2026, 7, 31), phase="closed"),
    )

    result = prices_service.refresh_price_cache_for_symbols(
        [prices_service.PriceRefreshSymbol(ticker="2318.HK", yahoo_symbol="2318.HK")],
        range_key="6m",
        incremental=True,
    )

    assert result[0]["ok"] is False
    assert "keine Daily-Bars" in result[0]["error_message"]


def test_empty_price_response_accepts_recent_cached_bar(monkeypatch) -> None:
    monkeypatch.setattr(prices_service, "get_latest_price_bar_dates", lambda tickers: {t: date(2026, 7, 30) for t in tickers})
    monkeypatch.setattr(prices_service, "write_price_bars", lambda ticker, bars, **kwargs: (0, False))
    monkeypatch.setattr(
        prices_service,
        "fetch_daily_price_bars_batch",
        lambda symbols, **kwargs: {symbol: [] for symbol in symbols},
    )
    monkeypatch.setattr(
        prices_service,
        "expected_us_market_session",
        lambda: ExpectedMarketSession(date=date(2026, 7, 31), phase="closed"),
    )

    result = prices_service.refresh_price_cache_for_symbols(
        [prices_service.PriceRefreshSymbol(ticker="HOLIDAY.L", yahoo_symbol="HOLIDAY.L")],
        range_key="6m",
        incremental=True,
    )

    assert result[0]["ok"] is True
    assert result[0]["cache_only"] is True


def _bar(bar_date: date) -> FetchedPriceBar:
    return FetchedPriceBar(
        date=bar_date,
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        adj_close=100.5,
        volume=1_000_000,
    )


def test_rate_limit_does_not_retry_every_symbol(monkeypatch) -> None:
    def rate_limited(*args, **kwargs):
        raise prices_service.YFRateLimitError()

    monkeypatch.setattr(prices_service, "fetch_daily_price_bars_batch", rate_limited)
    monkeypatch.setattr(prices_service, "refresh_price_cache_for_ticker", pytest.fail)

    results = prices_service.refresh_price_cache_for_symbols(
        [prices_service.PriceRefreshSymbol("AAA"), prices_service.PriceRefreshSymbol("BBB")],
        range_key="1m",
        incremental=False,
    )

    assert len(results) == 2
    assert all(item["provider_rate_limited"] and not item["ok"] for item in results)


def test_price_history_does_not_show_cached_candle_below_its_low(monkeypatch) -> None:
    from types import SimpleNamespace

    rows = [
        SimpleNamespace(**vars(_bar(date(2026, 11, 4))), source="yfinance"),
        SimpleNamespace(**{**vars(_bar(date(2026, 11, 5))), "close": 98.0}, source="yfinance"),
    ]
    monkeypatch.setattr(prices_service, "list_price_bars", lambda *args, **kwargs: rows)
    monkeypatch.setattr(prices_service, "get_price_cache_metadata", lambda *args: None)
    monkeypatch.setattr(
        prices_service, "expected_us_market_session",
        lambda: ExpectedMarketSession(date=date(2026, 11, 5), phase="closed"),
    )

    history = prices_service.get_price_history("AAPL")

    assert [point.date for point in history.points] == ["2026-11-04"]
    assert history.data_status == "stale"
