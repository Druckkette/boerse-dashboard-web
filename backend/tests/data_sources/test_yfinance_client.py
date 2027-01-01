from __future__ import annotations

from datetime import date

import pandas as pd

from app.data_sources.yfinance_client import (
    fetch_after_hours_quotes,
    fetch_daily_price_bars,
    fetch_daily_price_bars_batch,
    fetch_live_quotes_batch,
)


def test_fetch_daily_price_bars_passes_explicit_timeout(monkeypatch) -> None:
    import yfinance as yf

    seen: dict[str, object] = {}

    def fake_download(symbol: str, **kwargs):
        seen["symbol"] = symbol
        seen.update(kwargs)
        return pd.DataFrame(
            [
                {
                    "Open": 100.0,
                    "High": 102.0,
                    "Low": 99.0,
                    "Close": 101.0,
                    "Adj Close": 101.0,
                    "Volume": 1_000_000,
                }
            ],
            index=[pd.Timestamp(date(2026, 6, 19))],
        )

    monkeypatch.setattr(yf, "download", fake_download)

    bars = fetch_daily_price_bars("AAPL", period="1mo", timeout=7)

    assert len(bars) == 1
    assert seen["symbol"] == "AAPL"
    assert seen["timeout"] == 7
    assert seen["threads"] is False


def test_fetch_daily_price_bars_batch_splits_multi_ticker_frame(monkeypatch) -> None:
    import yfinance as yf

    seen: dict[str, object] = {}
    columns = pd.MultiIndex.from_tuples(
        [
            ("Open", "AAPL"),
            ("High", "AAPL"),
            ("Low", "AAPL"),
            ("Close", "AAPL"),
            ("Adj Close", "AAPL"),
            ("Volume", "AAPL"),
            ("Open", "MSFT"),
            ("High", "MSFT"),
            ("Low", "MSFT"),
            ("Close", "MSFT"),
            ("Adj Close", "MSFT"),
            ("Volume", "MSFT"),
        ]
    )
    frame = pd.DataFrame(
        [[100.0, 102.0, 99.0, 101.0, 101.0, 1_000_000, 200.0, 205.0, 198.0, 204.0, 204.0, 2_000_000]],
        columns=columns,
        index=[pd.Timestamp(date(2026, 6, 19))],
    )

    def fake_download(symbols: list[str], **kwargs):
        seen["symbols"] = symbols
        seen.update(kwargs)
        return frame

    monkeypatch.setattr(yf, "download", fake_download)

    result = fetch_daily_price_bars_batch(["AAPL", "MSFT"], period="1mo", timeout=9)

    assert seen["symbols"] == ["AAPL", "MSFT"]
    assert seen["timeout"] == 9
    assert result["AAPL"][0].close == 101.0
    assert result["MSFT"][0].close == 204.0


def test_fetch_daily_price_bars_batch_does_not_reuse_other_symbol_data(monkeypatch) -> None:
    import yfinance as yf

    columns = pd.MultiIndex.from_tuples(
        [
            ("Open", "AAPL"),
            ("High", "AAPL"),
            ("Low", "AAPL"),
            ("Close", "AAPL"),
            ("Adj Close", "AAPL"),
            ("Volume", "AAPL"),
        ]
    )
    frame = pd.DataFrame(
        [[100.0, 102.0, 99.0, 101.0, 101.0, 1_000_000]],
        columns=columns,
        index=[pd.Timestamp(date(2026, 6, 19))],
    )

    monkeypatch.setattr(yf, "download", lambda symbols, **kwargs: frame)

    result = fetch_daily_price_bars_batch(["AAPL", "MSFT"], period="1mo", timeout=9)

    assert result["AAPL"][0].close == 101.0
    assert result["MSFT"] == []


def test_fetch_after_hours_quotes_uses_post_market_price(monkeypatch) -> None:
    import yfinance as yf

    class FakeTicker:
        def __init__(self, symbol: str) -> None:
            self.symbol = symbol

        def get_info(self) -> dict:
            return {
                "regularMarketPrice": 100.0,
                "postMarketPrice": 102.5,
                "currency": "USD",
                "marketState": "POST",
            }

    monkeypatch.setattr(yf, "Ticker", FakeTicker)

    quotes = fetch_after_hours_quotes(["AAPL"])

    quote = quotes["AAPL"]
    assert quote.regular_price == 100.0
    assert quote.after_hours_price == 102.5
    assert quote.after_hours_change == 2.5
    assert quote.after_hours_change_pct == 2.5
    assert quote.market_state == "POST"


def test_fetch_live_quotes_batch_uses_one_intraday_request(monkeypatch) -> None:
    import yfinance as yf

    seen: dict[str, object] = {}
    columns = pd.MultiIndex.from_tuples([("Close", "AAPL"), ("Close", "MSFT")])
    quote_at = pd.Timestamp.now(tz="UTC").floor("min")
    frame = pd.DataFrame(
        [[101.25, 412.5]],
        columns=columns,
        index=[quote_at],
    )

    def fake_download(symbols, **kwargs):
        seen["symbols"] = symbols
        seen.update(kwargs)
        return frame

    monkeypatch.setattr(yf, "download", fake_download)

    quotes = fetch_live_quotes_batch(["AAPL", "MSFT"], timeout=7)

    assert seen["symbols"] == ["AAPL", "MSFT"]
    assert seen["interval"] == "1m"
    assert seen["prepost"] is True
    assert seen["timeout"] == 7
    assert quotes["AAPL"].price == 101.25
    assert quotes["MSFT"].price == 412.5
    assert quotes["AAPL"].trade_date == quote_at.date()


def test_fetch_live_quotes_batch_rejects_previous_day_bar(monkeypatch) -> None:
    import yfinance as yf

    stale_at = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=1)
    frame = pd.DataFrame(
        [{"Close": 99.5}],
        index=[stale_at],
    )
    monkeypatch.setattr(yf, "download", lambda symbols, **kwargs: frame)

    quote = fetch_live_quotes_batch(["AAPL"])["AAPL"]

    assert quote.price is None
    assert "Letzter Yahoo-Intraday-Kurs" in quote.error_message


def test_daily_download_keeps_company_split_events_after_investor_sale(monkeypatch):
    import yfinance as yf
    seen = {}
    def download(symbol, **kwargs):
        seen.update(kwargs)
        return pd.DataFrame({"Close": [100.0, 110.0], "Stock Splits": [0.0, 10.0]}, index=pd.to_datetime(["2026-01-02", "2026-06-12"]))
    monkeypatch.setattr(yf, "download", download)
    bars = fetch_daily_price_bars("TEST")
    assert seen["actions"] is True
    assert bars[0].stock_split == 0
    assert bars[1].stock_split == 10
    assert bars[0].split_adjustment_factor == 10
    assert bars[1].split_adjustment_factor == 1


def test_duplicate_daily_actions_cannot_multiply_the_adjustment_twice(monkeypatch):
    import pytest
    import yfinance as yf
    frame = pd.DataFrame({"Close": [100, 100], "Stock Splits": [10, 10]}, index=pd.to_datetime(["2026-06-12", "2026-06-12"]))
    monkeypatch.setattr(yf, "download", lambda *a, **k: frame)
    with pytest.raises(ValueError, match="Duplicate daily"):
        fetch_daily_price_bars("TEST")


def test_daily_batch_rejects_unlabelled_frame_and_limits_threads(monkeypatch) -> None:
    import yfinance as yf

    def download(symbols, **kwargs):
        assert kwargs["threads"] == 2
        return pd.DataFrame({"Close": [101.0]}, index=[pd.Timestamp("2026-06-19")])

    monkeypatch.setenv("YAHOO_DAILY_BATCH_THREADS", "2")
    monkeypatch.setattr(yf, "download", download)

    assert fetch_daily_price_bars_batch(["AAPL", "MSFT"]) == {"AAPL": [], "MSFT": []}


def test_daily_batch_keeps_valid_symbol_when_another_has_invalid_split(monkeypatch) -> None:
    import yfinance as yf

    frame = pd.DataFrame(
        [[101.0, 204.0, -2.0]],
        columns=pd.MultiIndex.from_tuples([("Close", "AAPL"), ("Close", "MSFT"), ("Stock Splits", "MSFT")]),
        index=[pd.Timestamp("2026-06-19")],
    )
    monkeypatch.setattr(yf, "download", lambda *args, **kwargs: frame)

    result = fetch_daily_price_bars_batch(["AAPL", "MSFT"])

    assert result["AAPL"][0].close == 101.0
    assert result["MSFT"] == []


def test_daily_history_drops_impossible_ohlc(monkeypatch) -> None:
    import yfinance as yf

    frame = pd.DataFrame(
        {"Open": [100.0, 100.0], "High": [103.0, 103.0], "Low": [99.0, 99.0], "Close": [101.0, 98.0]},
        index=pd.to_datetime(["2026-11-04", "2026-11-05"]),
    )
    monkeypatch.setattr(yf, "download", lambda *args, **kwargs: frame)

    bars = fetch_daily_price_bars("AAPL")

    assert [bar.date for bar in bars] == [date(2026, 11, 4)]


def test_regular_session_bar_aggregates_actual_intervals_and_rejects_gaps():
    from datetime import UTC, datetime, timedelta
    from app.data_sources.yfinance_client import _regular_session_bar

    opened = datetime(2026, 11, 6, 14, 30, tzinfo=UTC)
    intervals = pd.DataFrame(
        [(100, 105, 99, 104, 10), (104, 107, 103, 106, 20), (106, 108, 102, 103, 30)],
        index=pd.date_range(opened, periods=3, freq="5min"),
        columns=["Open", "High", "Low", "Close", "Volume"],
    )
    now = opened + timedelta(minutes=12)
    params = dict(interval_minutes=5, closes_at=opened + timedelta(minutes=15))
    bar = _regular_session_bar(intervals, opened, now, **params)
    assert bar is not None
    assert (bar.open, bar.high, bar.low, bar.close, bar.volume) == (100, 108, 99, 103, 60)
    assert _regular_session_bar(intervals.iloc[[0, 2]], opened, now, **params) is None
    assert _regular_session_bar(intervals, opened, params["closes_at"], **params) == bar
    assert _regular_session_bar(intervals.iloc[:-1], opened, params["closes_at"], **params) is None
    intervals.iloc[-1, 3] = 110
    assert _regular_session_bar(intervals, opened, now, **params) is None
