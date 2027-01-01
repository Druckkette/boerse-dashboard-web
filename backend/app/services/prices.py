from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from time import monotonic
from typing import Literal

from yfinance.exceptions import YFRateLimitError

from app.data_sources.yfinance_client import (
    FetchedPriceBar, fetch_daily_price_bars, fetch_daily_price_bars_batch, valid_daily_price_bounds,
)
from app.repositories import refresh_work
from app.repositories.prices import (
    PriceBarWrite,
    PriceRepositoryUnavailable,
    get_latest_price_bar_date,
    get_latest_price_bar_dates,
    get_price_cache_metadata,
    list_instrument_metadata,
    list_price_bars,
    write_price_bars,
)
from app.schemas import PriceBarPoint, PriceHistoryResponse, PriceRefreshResponse
from app.services.market_calendar import expected_us_market_session


PriceRange = Literal["1m", "3m", "6m", "1y", "2y", "5y"]

RANGE_DAYS: dict[PriceRange, int] = {
    "1m": 31,
    "3m": 93,
    "6m": 186,
    "1y": 370,
    "2y": 740,
    "5y": 1850,
}

YFINANCE_PERIOD_BY_RANGE: dict[PriceRange, str] = {
    "1m": "3mo",
    "3m": "6mo",
    "6m": "1y",
    "1y": "2y",
    "2y": "5y",
    "5y": "10y",
}

DEFAULT_INCREMENTAL_PRICE_OVERLAP_DAYS = 1
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PriceRefreshSymbol:
    ticker: str
    yahoo_symbol: str | None = None


def get_price_history(ticker: str, *, range_key: PriceRange = "1y") -> PriceHistoryResponse:
    clean = _normalize_ticker(ticker)
    start_date = date.today() - timedelta(days=RANGE_DAYS[range_key])
    cache_updated_at = None

    try:
        rows = list_price_bars(clean, start_date=start_date)
        metadata = get_price_cache_metadata(clean)
        cache_updated_at = metadata.cache_updated_at if metadata else None
    except PriceRepositoryUnavailable:
        rows = []

    valid_rows = [
        row for row in rows
        if row.close is not None
        and (getattr(row, "source", None) != "yfinance" or valid_daily_price_bounds(row))
    ]
    if valid_rows:
        response = _build_response(
            clean,
            range_key=range_key,
            source="database",
            points=[
                PriceBarPoint(
                    date=row.date.isoformat(),
                    open=row.open,
                    high=row.high,
                    low=row.low,
                    close=float(row.close),
                    adj_close=row.adj_close,
                    volume=row.volume,
                )
                for row in valid_rows
            ],
            cache_updated_at=cache_updated_at,
        )
        if len(valid_rows) != len(rows) and response.data_status == "fresh":
            response.data_status = "partial"
        return response

    return _build_response(
        clean,
        range_key=range_key,
        source="missing",
        points=[],
        cache_updated_at=None,
    )


def refresh_and_get_price_history(
    ticker: str,
    *,
    range_key: PriceRange = "1y",
    fetch_range_key: PriceRange = "2y",
    incremental: bool = True,
    timeout: int = 15,
    overlap_days: int = DEFAULT_INCREMENTAL_PRICE_OVERLAP_DAYS,
) -> PriceRefreshResponse:
    clean = _normalize_ticker(ticker)
    refresh_result = refresh_price_cache_for_ticker(
        clean,
        range_key=fetch_range_key,
        incremental=incremental,
        timeout=timeout,
        overlap_days=overlap_days,
    )
    history = get_price_history(clean, range_key=range_key)
    return PriceRefreshResponse(
        ticker=clean,
        ok=bool(refresh_result.get("ok")),
        refreshed_at=datetime.now(UTC),
        refresh=refresh_result,
        history=history,
    )


def refresh_price_cache_for_ticker(
    ticker: str,
    *,
    range_key: PriceRange = "1y",
    yahoo_symbol: str | None = None,
    incremental: bool = False,
    timeout: int = 15,
    overlap_days: int = DEFAULT_INCREMENTAL_PRICE_OVERLAP_DAYS,
) -> dict:
    clean = _normalize_ticker(ticker)
    fetch_symbol = (yahoo_symbol or clean).strip().upper()
    period = YFINANCE_PERIOD_BY_RANGE[range_key]
    latest_cached_date = _latest_cached_date(clean) if incremental else None
    start_date = (
        _incremental_start_date(latest_cached_date, overlap_days=overlap_days)
        if latest_cached_date
        else None
    )
    provider_started_at = datetime.now(UTC)
    fetched = fetch_daily_price_bars(fetch_symbol, period=period, start=start_date, timeout=timeout)
    result = _write_price_cache_result(
        ticker=clean,
        yahoo_symbol=fetch_symbol,
        fetched=fetched,
        latest_cached_date=latest_cached_date,
        start_date=start_date,
        timeout=timeout,
        overlap_days=overlap_days,
        batch=False,
        provider_started_at=provider_started_at,
    )
    _wake_price_dependents([result])
    return result


def refresh_price_cache_for_symbols(
    symbols: list[PriceRefreshSymbol],
    *,
    range_key: PriceRange = "1y",
    incremental: bool = False,
    timeout: int = 15,
    batch_size: int = 50,
    overlap_days: int = DEFAULT_INCREMENTAL_PRICE_OVERLAP_DAYS,
) -> list[dict]:
    period = YFINANCE_PERIOD_BY_RANGE[range_key]
    normalized = [_normalize_refresh_symbol(symbol) for symbol in symbols]
    normalized = [symbol for symbol in normalized if symbol is not None]
    if not normalized:
        return []

    results: list[dict] = []
    chunk_size = max(1, min(250, int(batch_size)))
    for index in range(0, len(normalized), chunk_size):
        chunk = normalized[index : index + chunk_size]
        chunk_results = _refresh_price_cache_chunk(
            chunk,
            period=period,
            range_key=range_key,
            incremental=incremental,
            timeout=timeout,
            overlap_days=overlap_days,
        )
        results.extend(chunk_results)
        _wake_price_dependents(chunk_results)
        if any(item.get("provider_rate_limited") for item in chunk_results):
            break
    return results


def _wake_price_dependents(results: list[dict]) -> None:
    changed = [item["ticker"] for item in results if item.get("price_revision_changed", False)]
    if not changed:
        return
    try:
        woken = refresh_work.wake_price_dependents(changed)
        if any(woken.values()):
            logger.info("Price refresh woke report work: %s", woken)
    except Exception:
        # A completed price refresh must remain published even if the optional
        # report queue is temporarily unavailable. Its backoff still applies.
        logger.exception("Could not wake report work after price refresh")


def _refresh_price_cache_chunk(
    symbols: list[PriceRefreshSymbol],
    *,
    period: str,
    range_key: PriceRange,
    incremental: bool,
    timeout: int,
    overlap_days: int,
) -> list[dict]:
    latest_by_ticker: dict[str, date | None] = {}
    if incremental:
        latest_by_ticker = get_latest_price_bar_dates(symbol.ticker for symbol in symbols)

    if not incremental:
        return _fetch_and_write_price_symbol_group(
            symbols,
            period=period,
            range_key=range_key,
            start=None,
            latest_by_ticker=latest_by_ticker,
            timeout=timeout,
            overlap_days=overlap_days,
        )

    grouped_by_start: dict[date | None, list[PriceRefreshSymbol]] = {}
    for symbol in symbols:
        ticker = _normalize_ticker(symbol.ticker)
        latest_cached_date = latest_by_ticker.get(ticker)
        start = (
            _incremental_start_date(latest_cached_date, overlap_days=overlap_days)
            if latest_cached_date
            else None
        )
        grouped_by_start.setdefault(start, []).append(symbol)

    result_by_ticker: dict[str, dict] = {}
    for start, group in grouped_by_start.items():
        group_results = _fetch_and_write_price_symbol_group(
            group,
            period=period,
            range_key=range_key,
            start=start,
            latest_by_ticker=latest_by_ticker,
            timeout=timeout,
            overlap_days=overlap_days,
        )
        for item in group_results:
            result_by_ticker[str(item.get("ticker") or "").upper()] = item
        if any(item.get("provider_rate_limited") for item in group_results):
            break

    ordered_results: list[dict] = []
    for symbol in symbols:
        ticker = _normalize_ticker(symbol.ticker)
        item = result_by_ticker.get(ticker)
        if item is not None:
            ordered_results.append(item)
    return ordered_results


def _fetch_and_write_price_symbol_group(
    symbols: list[PriceRefreshSymbol],
    *,
    period: str,
    range_key: PriceRange,
    start: date | None,
    latest_by_ticker: dict[str, date | None],
    timeout: int,
    overlap_days: int,
) -> list[dict]:
    fetch_symbols = list(dict.fromkeys(_fetch_symbol(symbol) for symbol in symbols))
    fetch_started = monotonic()
    provider_started_at = datetime.now(UTC)
    try:
        fetched_by_symbol = fetch_daily_price_bars_batch(
            fetch_symbols,
            period=period,
            start=start,
            timeout=timeout,
        )
    except YFRateLimitError:
        # Retrying each symbol immediately would multiply requests during throttling.
        logger.warning("Yahoo rate-limited price batch (%d symbols)", len(fetch_symbols))
        return [
            {"ticker": _normalize_ticker(symbol.ticker), "yahoo_symbol": _fetch_symbol(symbol),
             "ok": False, "records_seen": 0, "records_written": 0,
             "provider_rate_limited": True, "error_message": "Yahoo hat den Kursabruf begrenzt.",
             "source": "yfinance"}
            for symbol in symbols
        ]
    except Exception as exc:
        logger.info("Price provider batch failed after %.2fs (%d symbols)", monotonic() - fetch_started, len(fetch_symbols))
        return _refresh_price_cache_chunk_fallback(
            symbols,
            range_key=range_key,
            incremental=start is not None,
            timeout=timeout,
            overlap_days=overlap_days,
            batch_error=exc,
        )

    provider_seconds = monotonic() - fetch_started
    logger.info("Price provider batch took %.2fs (%d symbols)", provider_seconds, len(fetch_symbols))
    results: list[dict] = []
    for symbol in symbols:
        ticker = _normalize_ticker(symbol.ticker)
        fetch_symbol = _fetch_symbol(symbol)
        fetched = fetched_by_symbol.get(fetch_symbol, [])
        if start is not None:
            fetched = [bar for bar in fetched if bar.date >= start]
        results.append(
            _write_price_cache_result(
                ticker=ticker,
                yahoo_symbol=fetch_symbol,
                fetched=fetched,
                latest_cached_date=latest_by_ticker.get(ticker),
                start_date=start,
                timeout=timeout,
                overlap_days=overlap_days,
                batch=True,
                batch_size=len(symbols),
                batch_start_date=start,
                provider_started_at=provider_started_at,
            )
        )
    return results


def _refresh_price_cache_chunk_fallback(
    symbols: list[PriceRefreshSymbol],
    *,
    range_key: PriceRange,
    incremental: bool,
    timeout: int,
    overlap_days: int,
    batch_error: Exception,
) -> list[dict]:
    results: list[dict] = []
    for symbol in symbols:
        ticker = _normalize_ticker(symbol.ticker)
        fetch_symbol = _fetch_symbol(symbol)
        try:
            item = refresh_price_cache_for_ticker(
                ticker,
                range_key=range_key,
                yahoo_symbol=fetch_symbol,
                incremental=incremental,
                timeout=timeout,
                overlap_days=overlap_days,
            )
            item["batch_fallback"] = True
            item["batch_error_message"] = f"{type(batch_error).__name__}: {batch_error}"
            results.append(item)
        except Exception as exc:
            results.append(
                {
                    "ticker": ticker,
                    "yahoo_symbol": fetch_symbol,
                    "ok": False,
                    "records_seen": 0,
                    "records_written": 0,
                    "error_message": f"{type(exc).__name__}: {exc}",
                    "batch_error_message": f"{type(batch_error).__name__}: {batch_error}",
                    "source": "yfinance",
                }
            )
    return results


def _write_price_cache_result(
    *,
    ticker: str,
    yahoo_symbol: str,
    fetched: list[FetchedPriceBar],
    latest_cached_date: date | None,
    start_date: date | None,
    timeout: int,
    overlap_days: int,
    batch: bool,
    batch_size: int | None = None,
    batch_start_date: date | None = None,
    provider_started_at: datetime | None = None,
) -> dict:
    expected_session = expected_us_market_session()
    if (provider_started_at is not None and expected_session.phase == "closed" and expected_session.close_at
        and provider_started_at < expected_session.close_at):
        # A request that straddles the close can still contain provisional prices.
        fetched = [bar for bar in fetched if bar.date < expected_session.date]
    splits = {bar.date.isoformat(): float(bar.stock_split) for bar in fetched if getattr(bar, "stock_split", None)}
    if splits:
        reconciled = list_instrument_metadata([ticker]).get(ticker, {}).get("reconciled_stock_splits") or {}
        if (any(reconciled.get(day) != ratio for day, ratio in splits.items())
            and (latest_cached_date or _latest_cached_date(ticker))):
            from app.services.chart_price_repair import repair_chart_history

            repair = repair_chart_history(ticker, yahoo_symbol, start_date=fetched[0].date,
                                          end_date=fetched[-1].date, expected_splits=splits, min_fresh_bars=2)
            written = repair["records_written"]
            return {**repair, "ok": bool(written), "price_revision_changed": bool(written),
                    "provider_rate_limited": repair["reason_code"] == "rate_limited",
                    "error_message": "" if written else repair["message"], "fetch_mode": "split_repair"}
    writes = [
        PriceBarWrite(
            date=bar.date,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            adj_close=bar.adj_close,
            volume=bar.volume,
            stock_split=getattr(bar, "stock_split", None),
            split_adjustment_factor=getattr(bar, "split_adjustment_factor", None),
        )
        for bar in fetched
    ]
    write_started = monotonic()
    written, revision_changed = write_price_bars(ticker, writes, yahoo_symbol=yahoo_symbol)
    write_seconds = monotonic() - write_started
    latest_available_date = fetched[-1].date if fetched else latest_cached_date
    cache_is_recent = bool(
        latest_available_date
        and latest_available_date >= expected_session.date - timedelta(days=4)
    )
    ok = bool(fetched) or cache_is_recent
    result = {
        "ticker": ticker,
        "yahoo_symbol": yahoo_symbol,
        "ok": ok,
        "records_seen": len(fetched),
        "records_written": written,
        "price_revision_changed": revision_changed,
        "cache_only": not fetched and cache_is_recent,
        "price_db_write_seconds": round(write_seconds, 4),
        "first_date": fetched[0].date.isoformat() if fetched else None,
        "last_date": fetched[-1].date.isoformat() if fetched else None,
        "fetch_mode": "incremental" if start_date else "range",
        "incremental_start_date": start_date.isoformat() if start_date else None,
        "latest_cached_date": latest_cached_date.isoformat() if latest_cached_date else None,
        "timeout_seconds": max(3, int(timeout)),
        "overlap_days": _normalize_overlap_days(overlap_days),
        "batch": batch,
        "source": "yfinance",
    }
    if not ok:
        result["error_message"] = (
            "Yahoo lieferte keine Daily-Bars und der vorhandene Kurs-Cache ist veraltet."
        )
    if batch_size is not None:
        result["batch_size"] = batch_size
    if batch_start_date is not None:
        result["batch_start_date"] = batch_start_date.isoformat()
    return result


def _latest_cached_date(ticker: str) -> date | None:
    try:
        return get_latest_price_bar_date(ticker)
    except PriceRepositoryUnavailable:
        return None


def _incremental_start_date(
    latest_cached_date: date | None,
    *,
    overlap_days: int = DEFAULT_INCREMENTAL_PRICE_OVERLAP_DAYS,
) -> date | None:
    if latest_cached_date is None:
        return None
    # Smart Refresh runs twice per day, so the default overlap stays tight.
    # Larger repair windows can opt in via the job payload.
    return max(date(2000, 1, 1), latest_cached_date - timedelta(days=_normalize_overlap_days(overlap_days)))


def _build_response(
    ticker: str,
    *,
    range_key: PriceRange,
    source: Literal["database", "missing"],
    points: list[PriceBarPoint],
    cache_updated_at: datetime | None,
) -> PriceHistoryResponse:
    first_close = points[0].close if points else None
    last_close = points[-1].close if points else None
    change_pct = None
    if first_close and last_close:
        change_pct = (last_close / first_close - 1) * 100

    expected_session = expected_us_market_session()
    as_of = points[-1].date if points else datetime.now(UTC).date().isoformat()
    data_status = "missing"
    if source != "missing":
        data_status = "fresh" if points and points[-1].date >= expected_session.date.isoformat() else "stale"
    return PriceHistoryResponse(
        ticker=ticker,
        name=ticker,
        range=range_key,
        source=source,
        data_status=data_status,
        as_of=as_of,
        expected_as_of=expected_session.date.isoformat(),
        session_phase=expected_session.phase,
        first_date=points[0].date if points else None,
        last_date=points[-1].date if points else None,
        cache_updated_at=cache_updated_at,
        last_close=last_close,
        change_pct=change_pct,
        points=points,
    )
def _normalize_ticker(ticker: str) -> str:
    clean = ticker.strip().upper()
    if not clean:
        raise ValueError("Ticker must not be empty")
    return clean


def _normalize_refresh_symbol(symbol: PriceRefreshSymbol) -> PriceRefreshSymbol | None:
    try:
        ticker = _normalize_ticker(symbol.ticker)
    except ValueError:
        return None
    yahoo_symbol = (symbol.yahoo_symbol or ticker).strip().upper()
    return PriceRefreshSymbol(ticker=ticker, yahoo_symbol=yahoo_symbol or ticker)


def _fetch_symbol(symbol: PriceRefreshSymbol) -> str:
    return (symbol.yahoo_symbol or symbol.ticker).strip().upper()


def _normalize_overlap_days(value: object) -> int:
    try:
        return max(0, min(30, int(value)))
    except (TypeError, ValueError):
        return DEFAULT_INCREMENTAL_PRICE_OVERLAP_DAYS
