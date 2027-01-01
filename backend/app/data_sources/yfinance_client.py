from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from math import isfinite, isnan, prod
import logging
import os
from typing import Any

import pandas as pd
from app.data_sources.provider_usage import record_provider_event


logger = logging.getLogger(__name__)

LIVE_QUOTE_MAX_AGE = timedelta(minutes=30)


@dataclass(frozen=True)
class FetchedPriceBar:
    date: date
    open: float | None
    high: float | None
    low: float | None
    close: float
    adj_close: float | None
    volume: float | None
    stock_split: float | None = None
    split_adjustment_factor: float | None = None


@dataclass(frozen=True)
class FetchedFundamentals:
    ticker: str
    as_of: date
    source: str
    fiscal_period: str
    quarterly_eps_growth_pct: float | None
    annual_eps_growth_pct: float | None
    quarterly_revenue_growth_pct: float | None
    annual_revenue_growth_pct: float | None
    roe_pct: float | None
    profit_margin_pct: float | None
    trailing_eps: float | None
    institutional_holders: int | None
    institutional_ownership_pct: float | None
    next_earnings_date: date | None
    beta: float | None


@dataclass(frozen=True)
class FetchedCompanyProfile:
    ticker: str
    sector: str
    industry: str
    source: str = "yfinance"


def fetch_company_profile(symbol: str) -> FetchedCompanyProfile:
    """Fetch slow-changing business metadata and surface provider failures to callers."""
    import yfinance as yf

    clean = symbol.strip().upper()
    if not clean:
        return FetchedCompanyProfile(ticker="", sector="", industry="")
    record_provider_event("yahoo_requests")
    info = yf.Ticker(clean).get_info()
    if not isinstance(info, dict):
        info = {}
    return FetchedCompanyProfile(
        ticker=clean,
        sector=str(info.get("sector") or "").strip(),
        industry=str(info.get("industry") or "").strip(),
    )


@dataclass(frozen=True)
class FetchedAfterHoursQuote:
    ticker: str
    regular_price: float | None
    after_hours_price: float | None
    after_hours_change: float | None
    after_hours_change_pct: float | None
    currency: str
    market_state: str
    source: str
    fetched_at: datetime
    error_message: str = ""


@dataclass(frozen=True)
class FetchedLiveQuote:
    ticker: str
    price: float | None
    quote_at: datetime | None
    trade_date: date | None
    source: str
    fetched_at: datetime
    error_message: str = ""


def fetch_daily_price_bars(
    symbol: str,
    *,
    period: str = "1y",
    start: date | None = None,
    end: date | None = None,
    timeout: int = 15,
) -> list[FetchedPriceBar]:
    """Fetch daily OHLC bars from yfinance for worker-side cache refreshes."""
    import yfinance as yf

    clean_symbol = symbol.strip().upper()
    if not clean_symbol:
        return []

    download_kwargs = _download_kwargs(period=period, start=start, timeout=timeout)
    if end is not None:
        download_kwargs["end"] = end.isoformat()
    frame = yf.download(clean_symbol, **download_kwargs)
    if frame.empty:
        return []

    normalized = _normalize_download_frame(frame, clean_symbol)
    return _bars_from_frame(normalized)


def fetch_daily_price_bars_strict(
    symbol: str,
    *,
    period: str = "1y",
    start: date | None = None,
    end: date | None = None,
    timeout: int = 15,
) -> list[FetchedPriceBar]:
    """Fetch one history without hiding provider failures or retrying locally.

    ``start`` is inclusive and ``end`` exclusive. Unlike ``yf.download``, direct
    history with local ``raise_errors=True`` lets callers stop on throttling
    without changing yfinance's shared exception configuration.
    """
    import yfinance as yf

    clean_symbol = symbol.strip().upper()
    if not clean_symbol:
        return []
    history_kwargs = {
        key: value
        for key, value in _download_kwargs(period=period, start=start, timeout=timeout).items()
        if key not in {"progress", "threads"}
    }
    history_kwargs.update(
        back_adjust=False,
        repair=False,
        rounding=False,
        keepna=True,
        raise_errors=True,
    )
    if end is not None:
        history_kwargs["end"] = end.isoformat()
    record_provider_event("yahoo_requests")
    frame = yf.Ticker(clean_symbol).history(**history_kwargs)
    if frame.empty:
        return []
    return _bars_from_frame(_normalize_download_frame(frame, clean_symbol))


def fetch_daily_price_bars_batch(
    symbols: list[str],
    *,
    period: str = "1y",
    rejected: dict[str, str] | None = None,
    start: date | None = None,
    end: date | None = None,
    timeout: int = 15,
) -> dict[str, list[FetchedPriceBar]]:
    """Fetch daily OHLC bars for several symbols with one yfinance request."""
    import yfinance as yf

    clean_symbols = list(dict.fromkeys(symbol.strip().upper() for symbol in symbols if symbol and symbol.strip()))
    if not clean_symbols:
        return {}
    if len(clean_symbols) == 1 and rejected is None:
        return {
            clean_symbols[0]: fetch_daily_price_bars(
                clean_symbols[0],
                period=period,
                start=start,
                **({"end": end} if end is not None else {}),
                timeout=timeout,
            )
        }

    if rejected is not None:
        rejected.update(dict.fromkeys(clean_symbols, "no_daily_response"))
    download_kwargs = _download_kwargs(period=period, start=start, timeout=timeout)
    if end is not None:
        download_kwargs["end"] = end.isoformat()
    download_kwargs["group_by"] = "column"
    download_kwargs["threads"] = 2 if os.environ.get("YAHOO_DAILY_BATCH_THREADS") == "2" else False
    record_provider_event("yahoo_batches")
    frame = yf.download(clean_symbols, **download_kwargs)
    if frame is not None and not frame.empty:
        record_provider_event("yahoo_nonempty")
    result: dict[str, list[FetchedPriceBar]] = {symbol: [] for symbol in clean_symbols}
    if frame is None or frame.empty:
        return result
    if len(clean_symbols) > 1 and not isinstance(frame.columns, pd.MultiIndex):
        logger.warning("Ignoring Yahoo batch without symbol labels (%d requested)", len(clean_symbols))
        return result

    for symbol in clean_symbols:
        normalized = _normalize_download_frame(frame, symbol)
        if rejected is not None and "Close" in normalized:
            rejected[symbol] = ("invalid_daily_ohlc" if normalized["Close"].notna().any()
                                else "no_daily_close")
        try:
            result[symbol] = _bars_from_frame(normalized)
            if rejected is not None and result[symbol]:
                rejected[symbol] = "incomplete_daily_or_no_volume"
        except (ValueError, TypeError) as exc:
            logger.warning("Ignoring invalid Yahoo daily bars for %s: %s", symbol, exc)
    return result


def fetch_regular_session_bars_batch(
    symbols: list[str], *, opened_at: datetime, closes_at: datetime, timeout: int = 15,
    interval_minutes: int = 30, bounded: bool = False,
) -> dict[str, FetchedPriceBar]:
    """Build session bars from Yahoo's regular-session intervals."""
    import yfinance as yf

    if not symbols:
        return {}
    window = {"start": opened_at, "end": closes_at} if bounded else {"period": "1d"}
    frame = yf.download(
        symbols, **window, interval=f"{interval_minutes}m", prepost=False, auto_adjust=False,
        progress=False, threads=False, timeout=timeout, group_by="column",
    )
    if frame is None or frame.empty:
        return {}
    if len(symbols) > 1 and not isinstance(frame.columns, pd.MultiIndex):
        return {}
    bars = {}
    for symbol in symbols:
        bar = _regular_session_bar(
            _normalize_download_frame(frame, symbol), opened_at, datetime.now(UTC),
            interval_minutes=interval_minutes, closes_at=closes_at,
        )
        if bar is not None and (not bounded or bar.volume > 0):
            bars[symbol] = bar
    return bars


def _regular_session_bar(
    frame: pd.DataFrame, opened_at: datetime, now: datetime, *,
    interval_minutes: int, closes_at: datetime,
) -> FetchedPriceBar | None:
    fields = ["Open", "High", "Low", "Close", "Volume"]
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.tz is None or not set(fields) <= set(frame.columns):
        return None
    rows = frame.loc[
        (frame.index >= opened_at) & (frame.index < closes_at) & (frame.index <= now), fields
    ].dropna(how="all").sort_index()
    if rows.empty or rows.isna().any().any():
        return None
    start, end = rows.index[0], rows.index[-1]
    interval = timedelta(minutes=interval_minutes)
    if start != opened_at or (now < closes_at and now - end > interval + timedelta(minutes=15)):
        return None
    expected = (
        pd.date_range(start, pd.Timestamp(closes_at).tz_convert(start.tz), freq=interval, inclusive="left")
        if now >= closes_at else pd.date_range(start, end, freq=interval)
    )
    if not rows.index.equals(expected):
        return None
    if not all(isfinite(value) and value >= 0 for row in rows.itertuples(index=False, name=None) for value in row):
        return None
    if ((rows["Low"] <= 0) | (rows["Low"] > rows[["Open", "Close"]].min(axis=1))
        | (rows["High"] < rows[["Open", "Close"]].max(axis=1))).any():
        return None
    return FetchedPriceBar(
        date=opened_at.date(), open=float(rows["Open"].iloc[0]), high=float(rows["High"].max()),
        low=float(rows["Low"].min()), close=float(rows["Close"].iloc[-1]), adj_close=None,
        volume=float(rows["Volume"].sum()),
    )


def fetch_after_hours_quotes(symbols: list[str]) -> dict[str, FetchedAfterHoursQuote]:
    """Fetch Yahoo quote data for portfolio after-hours display.

    yfinance exposes Yahoo's quote fields through ``Ticker.get_info()``. The
    important fields for this use case are ``postMarketPrice`` and the regular
    market price. Missing post-market data is returned as an unavailable quote
    instead of falling back silently to the regular close.
    """
    import yfinance as yf

    clean_symbols = list(dict.fromkeys(symbol.strip().upper() for symbol in symbols if symbol and symbol.strip()))
    fetched_at = datetime.now(UTC)
    quotes: dict[str, FetchedAfterHoursQuote] = {}
    for symbol in clean_symbols:
        try:
            info = _safe_info(yf.Ticker(symbol))
            regular_price = _first_float(
                info,
                "regularMarketPrice",
                "currentPrice",
                "regularMarketPreviousClose",
                "previousClose",
            )
            after_price = _first_float(info, "postMarketPrice")
            after_change = _first_float(info, "postMarketChange")
            after_change_pct = _normalize_percent(_first_float(info, "postMarketChangePercent"))
            if after_price is None and after_change is not None and regular_price is not None:
                after_price = regular_price + after_change
            if after_price is not None and regular_price is not None and regular_price > 0:
                after_change = after_price - regular_price
                after_change_pct = after_change / regular_price * 100
            quotes[symbol] = FetchedAfterHoursQuote(
                ticker=symbol,
                regular_price=regular_price,
                after_hours_price=after_price,
                after_hours_change=after_change,
                after_hours_change_pct=after_change_pct,
                currency=str(info.get("currency") or "USD"),
                market_state=str(info.get("marketState") or ""),
                source="yfinance",
                fetched_at=fetched_at,
                error_message="" if after_price is not None else "Yahoo liefert aktuell keinen After-Market-Kurs.",
            )
        except Exception as exc:  # noqa: BLE001 - a single quote failure must not break the portfolio response
            quotes[symbol] = FetchedAfterHoursQuote(
                ticker=symbol,
                regular_price=None,
                after_hours_price=None,
                after_hours_change=None,
                after_hours_change_pct=None,
                currency="USD",
                market_state="",
                source="yfinance",
                fetched_at=fetched_at,
                error_message=f"{type(exc).__name__}: {exc}",
            )
    return quotes


def fetch_live_quotes_batch(
    symbols: list[str],
    *,
    timeout: int = 10,
) -> dict[str, FetchedLiveQuote]:
    """Fetch the latest intraday price for all symbols in one Yahoo request.

    The ATR monitor calls this frequently, so ticker-wise ``get_info`` requests
    would be too slow and too easy to rate-limit. A quote from an older trading
    date is marked unavailable instead of being mistaken for a current price.
    """
    import yfinance as yf

    clean_symbols = list(dict.fromkeys(symbol.strip().upper() for symbol in symbols if symbol and symbol.strip()))
    if not clean_symbols:
        return {}

    fetched_at = datetime.now(UTC)
    try:
        frame = yf.download(
            clean_symbols,
            period="1d",
            interval="1m",
            prepost=True,
            auto_adjust=False,
            progress=False,
            threads=True,
            timeout=max(3, int(timeout)),
            group_by="column",
        )
    except Exception as exc:  # noqa: BLE001 - a failed batch is retried by the next monitor tick
        error = f"{type(exc).__name__}: {exc}"
        return {
            symbol: FetchedLiveQuote(
                ticker=symbol,
                price=None,
                quote_at=None,
                trade_date=None,
                source="yfinance_intraday_batch",
                fetched_at=fetched_at,
                error_message=error,
            )
            for symbol in clean_symbols
        }

    quotes: dict[str, FetchedLiveQuote] = {}
    for symbol in clean_symbols:
        normalized = _normalize_download_frame(frame, symbol)
        close = (
            pd.to_numeric(normalized["Close"], errors="coerce").dropna()
            if isinstance(normalized, pd.DataFrame) and "Close" in normalized.columns
            else pd.Series(dtype=float)
        )
        if close.empty:
            quotes[symbol] = FetchedLiveQuote(
                ticker=symbol,
                price=None,
                quote_at=None,
                trade_date=None,
                source="yfinance_intraday_batch",
                fetched_at=fetched_at,
                error_message="Yahoo liefert keinen aktuellen Intraday-Kurs.",
            )
            continue

        timestamp = pd.Timestamp(close.index[-1])
        trade_date = timestamp.date()
        quote_at = timestamp.to_pydatetime()
        if quote_at.tzinfo is None:
            quote_at = quote_at.replace(tzinfo=UTC)
        else:
            quote_at = quote_at.astimezone(UTC)
        quote_age = fetched_at - quote_at
        is_fresh = -timedelta(minutes=5) <= quote_age <= LIVE_QUOTE_MAX_AGE
        quotes[symbol] = FetchedLiveQuote(
            ticker=symbol,
            price=_float_or_none(close.iloc[-1]) if is_fresh else None,
            quote_at=quote_at,
            trade_date=trade_date,
            source="yfinance_intraday_batch",
            fetched_at=fetched_at,
            error_message=(
                ""
                if is_fresh
                else f"Letzter Yahoo-Intraday-Kurs ist {max(0, int(quote_age.total_seconds() // 60))} Minuten alt."
            ),
        )
    return quotes


def _download_kwargs(*, period: str, start: date | None, timeout: int) -> dict[str, Any]:
    download_kwargs: dict[str, Any] = {
        "interval": "1d",
        "auto_adjust": False,
        "actions": True,
        "progress": False,
        "threads": False,
        "timeout": max(3, int(timeout)),
    }
    if start is not None:
        download_kwargs["start"] = start.isoformat()
    else:
        download_kwargs["period"] = period
    return download_kwargs


def _bars_from_frame(normalized: pd.DataFrame) -> list[FetchedPriceBar]:
    if "Close" not in normalized.columns:
        return []
    if pd.Index([pd.Timestamp(stamp).date() for stamp in normalized.index]).has_duplicates:
        raise ValueError("Duplicate daily price observations")

    split_events = []
    if "Stock Splits" in normalized.columns:
        for stamp, value in normalized["Stock Splits"].items():
            ratio = _float_or_none(value)
            if ratio:
                if not isfinite(ratio) or ratio <= 0:
                    raise ValueError("Invalid provider stock split")
                split_events.append((pd.Timestamp(stamp).date(), ratio))
    normalized = normalized.dropna(subset=["Close"]).sort_index()
    bars: list[FetchedPriceBar] = []
    for index, row in normalized.iterrows():
        bar_date = index.date() if hasattr(index, "date") else pd.Timestamp(index).date()
        close = _float_or_none(row.get("Close"))
        if close is None:
            continue
        bar = FetchedPriceBar(
            date=bar_date,
            open=_float_or_none(row.get("Open")),
            high=_float_or_none(row.get("High")),
            low=_float_or_none(row.get("Low")),
            close=close,
            adj_close=_float_or_none(row.get("Adj Close")),
            volume=_float_or_none(row.get("Volume")),
            stock_split=_float_or_none(row.get("Stock Splits")),
            split_adjustment_factor=prod(ratio for day, ratio in split_events if day > bar_date) if "Stock Splits" in normalized.columns else None,
        )
        if valid_daily_price_bounds(bar):
            bars.append(bar)
        else:
            logger.warning("Ignoring inconsistent Yahoo daily candle on %s", bar_date)
    return bars



def valid_daily_price_bounds(bar: Any) -> bool:
    values = (bar.open, bar.high, bar.low, bar.close)
    if bar.close is None or any(value is not None and not isfinite(value) for value in values):
        return False
    body = [value for value in (bar.open, bar.close) if value is not None]
    return (
        (bar.low is None or bar.low <= min(body))
        and (bar.high is None or bar.high >= max(body))
    )


def probe_daily_price_symbol(symbol: str, *, period: str = "1mo") -> dict:
    """Return a compact yfinance availability probe for a symbol candidate."""
    clean_symbol = symbol.strip().upper()
    if not clean_symbol:
        return {"symbol": clean_symbol, "ok": False, "records_seen": 0, "error_message": "Leeres Symbol."}
    try:
        bars = fetch_daily_price_bars(clean_symbol, period=period)
    except Exception as exc:
        return {
            "symbol": clean_symbol,
            "ok": False,
            "records_seen": 0,
            "error_message": f"{type(exc).__name__}: {exc}",
        }
    return {
        "symbol": clean_symbol,
        "ok": bool(bars),
        "records_seen": len(bars),
        "last_date": bars[-1].date.isoformat() if bars else None,
        "last_close": bars[-1].close if bars else None,
        "error_message": "" if bars else "Keine Daily-Bars gefunden.",
    }


def fetch_fundamentals(symbol: str, *, include_holders: bool = True, include_calendar: bool = True) -> FetchedFundamentals:
    """Fetch a compact fundamental snapshot for worker-side caching."""
    import yfinance as yf

    clean_symbol = symbol.strip().upper()
    if not clean_symbol:
        raise ValueError("symbol must not be empty")

    ticker = yf.Ticker(clean_symbol)
    info = _safe_info(ticker)
    return FetchedFundamentals(
        ticker=clean_symbol,
        as_of=date.today(),
        source="yfinance",
        fiscal_period=str(info.get("mostRecentQuarter") or info.get("lastFiscalYearEnd") or ""),
        quarterly_eps_growth_pct=_ratio_to_pct(
            info.get("earningsQuarterlyGrowth") or info.get("quarterlyEarningsGrowth")
        ),
        annual_eps_growth_pct=_ratio_to_pct(info.get("earningsGrowth")),
        quarterly_revenue_growth_pct=_ratio_to_pct(
            info.get("revenueGrowth") or info.get("quarterlyRevenueGrowth")
        ),
        annual_revenue_growth_pct=_ratio_to_pct(info.get("annualRevenueGrowth")),
        roe_pct=_ratio_to_pct(info.get("returnOnEquity")),
        profit_margin_pct=_ratio_to_pct(info.get("profitMargins")),
        trailing_eps=_float_or_none(info.get("trailingEps")),
        institutional_holders=None,
        institutional_ownership_pct=None,
        next_earnings_date=_next_earnings_date(ticker) if include_calendar else None,
        beta=_float_or_none(info.get("beta")),
    )


def _normalize_download_frame(frame: pd.DataFrame, symbol: str) -> pd.DataFrame:
    if not isinstance(frame.columns, pd.MultiIndex):
        return frame

    last_level = frame.columns.get_level_values(-1)
    if symbol in set(str(value).upper() for value in last_level):
        for value in last_level:
            if str(value).upper() == symbol:
                return frame.xs(value, axis=1, level=-1)

    first_level = frame.columns.get_level_values(0)
    if symbol in set(str(value).upper() for value in first_level):
        for value in first_level:
            if str(value).upper() == symbol:
                return frame.xs(value, axis=1, level=0)

    return pd.DataFrame(index=frame.index)


def _safe_info(ticker: Any) -> dict:
    try:
        record_provider_event("yahoo_requests")
        info = ticker.get_info()
    except Exception:
        try:
            info = ticker.info
        except Exception:
            info = {}
    return info if isinstance(info, dict) else {}


def _first_float(source: dict, *keys: str) -> float | None:
    for key in keys:
        value = _float_or_none(source.get(key))
        if value is not None:
            return value
    return None


def _normalize_percent(value: float | None) -> float | None:
    if value is None:
        return None
    # Yahoo/yfinance has returned both 0.42 and 0.0042 style values over time.
    return value * 100 if abs(value) <= 1 else value


def _next_earnings_date(ticker: Any) -> date | None:
    try:
        record_provider_event("yahoo_requests")
        frame = ticker.get_earnings_dates(limit=12)
    except Exception:
        return None
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return None
    now = pd.Timestamp.utcnow()
    try:
        index = pd.DatetimeIndex(frame.index)
    except Exception:
        return None
    if index.tz is None:
        index = index.tz_localize("UTC")
    else:
        index = index.tz_convert("UTC")
    future = index[index > now]
    if future.empty:
        return None
    return future.min().date()


def _ratio_to_pct(value: Any) -> float | None:
    number = _float_or_none(value)
    if number is None:
        return None
    if abs(number) <= 5:
        return number * 100
    return number


def _float_or_none(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    number = float(value)
    if isnan(number):
        return None
    return number
