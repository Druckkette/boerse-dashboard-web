from __future__ import annotations

import pytest

from app.repositories import jobs as job_repository
from app.workers.tasks import refresh_prices as refresh_prices_module


@pytest.fixture(autouse=True)
def reset_jobs(monkeypatch) -> None:
    job_repository.clear_memory_jobs()
    monkeypatch.setattr(refresh_prices_module, "refresh_portfolio_curve_prices", lambda: {"ok": True})


def test_split_basis_job_republishes_local_rs_for_the_full_universe(monkeypatch) -> None:
    from app.services import chart_price_repair, relative_strength

    monkeypatch.setattr(refresh_prices_module, "list_suspect_price_bases", lambda **kwargs: [("GOSS", "GOSS")])
    monkeypatch.setattr(refresh_prices_module, "save_instrument_metadata", lambda *args: None)
    monkeypatch.setattr(refresh_prices_module, "_wake_price_dependents", lambda rows: None)
    monkeypatch.setattr(refresh_prices_module, "list_universe_tickers", lambda *, limit: ["AAPL", "GOSS"])
    monkeypatch.setattr(chart_price_repair, "repair_chart_history", lambda *args, **kwargs: {
        "records_written": 350, "reason_code": "repaired",
    })
    monkeypatch.setattr(relative_strength, "refresh_relative_strength_ratings", lambda *, tickers: {
        "ok": True, "ratings_count": len(tickers),
    })
    payload = {"repair_price_basis": True}
    job = job_repository.create_job("refresh_prices", payload)

    result = refresh_prices_module.refresh_prices.run(job.job_id, payload)

    assert result["repaired_count"] == 1
    assert result["relative_strength"]["ratings_count"] == 2
    assert job_repository.get_job(job.job_id).status == "done"


def test_refresh_prices_volatility_preset(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        seen.extend(symbol.ticker for symbol in symbols)
        return [
            {
                "ticker": symbol.ticker,
                "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                "ok": True,
                "records_seen": 10,
                "records_written": 10,
                "first_date": "2025-01-01",
                "last_date": "2025-01-10",
                "source": "yfinance",
            }
            for symbol in symbols
        ]

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    job = job_repository.create_job("refresh_prices", {"preset": "volatility", "range": "1y"})

    result = refresh_prices_module.refresh_prices.run(job.job_id, job.payload)
    updated = job_repository.get_job(job.job_id)

    assert result["ok"] is True
    assert result["preset"] == "volatility"
    assert result["tickers"] == ["SPY", "^VIX", "VXX"]
    assert seen == ["SPY", "^VIX", "VXX"]
    assert result["success_count"] == 3
    assert result["failure_count"] == 0
    assert updated is not None
    assert updated.status == "done"


def test_refresh_prices_all_preset_includes_trend_benchmark_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    monkeypatch.setattr(
        refresh_prices_module,
        "resolve_universe_price_symbols",
        lambda **kwargs: [
            refresh_prices_module._SimplePriceSymbol(source_ticker="AAA", yahoo_symbol="AAA"),
        ],
    )

    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        seen.extend(symbol.ticker for symbol in symbols)
        return [
            {
                "ticker": symbol.ticker,
                "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                "ok": True,
                "records_seen": 1,
                "records_written": 1,
                "source": "yfinance",
            }
            for symbol in symbols
        ]

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    job = job_repository.create_job("refresh_prices", {"preset": "all", "range": "6m"})

    result = refresh_prices_module.refresh_prices.run(job.job_id, job.payload)

    assert result["ok"] is True
    assert "AAA" in seen
    assert "^GSPC" in seen
    assert "SPY" in seen
    assert "EURUSD=X" in seen


def test_refresh_prices_passes_incremental_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, bool]] = []

    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        seen.extend((symbol.ticker, incremental) for symbol in symbols)
        return [
            {
                "ticker": symbol.ticker,
                "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                "ok": True,
                "records_seen": 1,
                "records_written": 1,
                "source": "yfinance",
            }
            for symbol in symbols
        ]

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    payload = {"tickers": ["AAA"], "range": "6m", "incremental": True}
    job = job_repository.create_job("refresh_prices", payload)

    result = refresh_prices_module.refresh_prices.run(job.job_id, payload)

    assert result["ok"] is True
    assert result["incremental"] is True
    assert result["overlap_days"] == 1
    assert seen == [("AAA", True)]


def test_refresh_prices_passes_provider_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []

    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        seen.append(timeout)
        return [
            {
                "ticker": symbol.ticker,
                "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                "ok": True,
                "records_seen": 1,
                "records_written": 1,
                "source": "yfinance",
            }
            for symbol in symbols
        ]

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    payload = {"tickers": ["AAA"], "range": "6m", "price_provider_timeout_seconds": 7}
    job = job_repository.create_job("refresh_prices", payload)

    result = refresh_prices_module.refresh_prices.run(job.job_id, payload)

    assert result["ok"] is True
    assert result["provider_timeout_seconds"] == 7
    assert seen == [7]


def test_refresh_prices_passes_overlap_override(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []

    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        seen.append(overlap_days)
        return [
            {
                "ticker": symbol.ticker,
                "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                "ok": True,
                "records_seen": 1,
                "records_written": 1,
                "source": "yfinance",
            }
            for symbol in symbols
        ]

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    payload = {"tickers": ["AAA"], "range": "6m", "incremental": True, "price_overlap_days": 3}
    job = job_repository.create_job("refresh_prices", payload)

    result = refresh_prices_module.refresh_prices.run(job.job_id, payload)

    assert result["ok"] is True
    assert result["overlap_days"] == 3
    assert seen == [3]


def test_refresh_prices_continues_after_single_ticker_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        items = []
        for symbol in symbols:
            if symbol.ticker == "BAD":
                items.append(
                    {
                        "ticker": symbol.ticker,
                        "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                        "ok": False,
                        "records_seen": 0,
                        "records_written": 0,
                        "error_message": "RuntimeError: upstream rejected ticker",
                        "source": "yfinance",
                    }
                )
                continue
            items.append(
                {
                    "ticker": symbol.ticker,
                    "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                    "ok": True,
                    "records_seen": 5,
                    "records_written": 5,
                    "source": "yfinance",
                }
            )
        return items

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    payload = {"tickers": ["AAA", "BAD", "CCC"], "range": "1y"}
    job = job_repository.create_job("refresh_prices", payload)

    result = refresh_prices_module.refresh_prices.run(job.job_id, payload)
    updated = job_repository.get_job(job.job_id)

    assert result["ok"] is False
    assert result["partial"] is True
    assert result["success_count"] == 2
    assert result["failure_count"] == 1
    assert result["failed_tickers"] == ["BAD"]
    assert result["records_written"] == 10
    assert updated is not None
    assert updated.status == "done"
    assert "teilweise" in updated.message


def test_refresh_prices_marks_job_failed_when_all_tickers_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_refresh(
        symbols: list,
        *,
        range_key: str,
        incremental: bool = False,
        timeout: int = 15,
        batch_size: int = 50,
        overlap_days: int = 1,
    ) -> list[dict]:
        return [
            {
                "ticker": symbol.ticker,
                "yahoo_symbol": symbol.yahoo_symbol or symbol.ticker,
                "ok": False,
                "records_seen": 0,
                "records_written": 0,
                "error_message": f"RuntimeError: {symbol.ticker} unavailable",
                "source": "yfinance",
            }
            for symbol in symbols
        ]

    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", fake_refresh)
    payload = {"tickers": ["AAA", "BBB"], "range": "1y"}
    job = job_repository.create_job("refresh_prices", payload)

    result = refresh_prices_module.refresh_prices.run(job.job_id, payload)
    updated = job_repository.get_job(job.job_id)

    assert result["ok"] is False
    assert result["success_count"] == 0
    assert result["failure_count"] == 2
    assert result["failed_tickers"] == ["AAA", "BBB"]
    assert updated is not None
    assert updated.status == "failed"
    assert updated.error_message == "Kein Ticker konnte aktualisiert werden."


def test_candle_repair_checks_only_flagged_symbols_and_preserves_mapping(monkeypatch) -> None:
    seen = []

    def candidates(*, through, limit):
        assert limit == 100
        return [("BRK.B", "BRK-B")]

    def refresh(symbols, **kwargs):
        seen.extend((item.ticker, item.yahoo_symbol) for item in symbols)
        assert kwargs["incremental"] is True
        assert kwargs["overlap_days"] == 7
        return [{"ticker": "BRK.B", "ok": True, "records_seen": 1, "records_written": 1}]

    monkeypatch.setattr(refresh_prices_module, "list_inconsistent_yahoo_symbols", candidates)
    monkeypatch.setattr(refresh_prices_module, "refresh_price_cache_for_symbols", refresh)
    monkeypatch.setattr(refresh_prices_module, "resolve_universe_price_symbols", lambda **kwargs: pytest.fail("Unexpected universe fetch"))
    monkeypatch.setattr(refresh_prices_module, "refresh_portfolio_curve_prices", lambda: pytest.fail("Unexpected portfolio refresh"))
    job = job_repository.create_job("refresh_prices", {
        "repair_inconsistent_yahoo": True, "limit": 500, "incremental": True, "price_overlap_days": 7,
    })

    result = refresh_prices_module.refresh_prices.run(job.job_id, job.payload)

    assert result["ok"] is True
    assert seen == [("BRK.B", "BRK-B")]
