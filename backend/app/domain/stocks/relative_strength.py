from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd


RS_METHOD_UNIVERSE_PERCENTILE = "universe_percentile"
RS_PRICE_BASIS_VERSION = 3
RS_RATING_MODEL = "fred_rs_compatible_v3"
DEFAULT_RS_WINDOWS: tuple[tuple[int, float], ...] = ((63, 0.4), (126, 0.2), (189, 0.2), (252, 0.2))


@dataclass(frozen=True)
class ClosePoint:
    date: date
    close: float


@dataclass(frozen=True)
class RelativeStrengthRating:
    ticker: str
    date: date
    rating: int
    score: float
    percentile: float
    method: str
    universe_size: int
    metadata: dict[str, Any]


@dataclass(frozen=True)
class RelativeStrengthLine:
    date: date
    metadata: dict[str, Any]


def compute_relative_strength_line(
    stock_points: Sequence[Any],
    benchmark_points: Sequence[Any],
    *,
    verified_stock_jumps: set[str] | None = None,
    verified_benchmark_jumps: set[str] | None = None,
) -> RelativeStrengthLine | None:
    """Calculate one stock's technical RS line without deriving a universe rank."""

    stock_close = _coerce_close_series(stock_points)
    benchmark_close = _coerce_close_series(benchmark_points)
    if _unverified_jump(stock_close, verified_stock_jumps) or _unverified_jump(benchmark_close, verified_benchmark_jumps):
        return None
    raw_rs = _build_relative_strength_line(stock_close, benchmark_close, normalize_to=None)
    plot_rs = _build_relative_strength_line(stock_close, benchmark_close, normalize_to=100.0)
    if raw_rs is None or plot_rs is None or plot_rs.empty:
        return None
    return RelativeStrengthLine(
        date=plot_rs.index[-1].date(),
        metadata=_build_metadata(stock_close, raw_rs, plot_rs),
    )


def compute_relative_strength_ratings(
    series: Mapping[str, Sequence[Any]],
    *,
    benchmark_ticker: str = "SPY",
    technical_series: Mapping[str, Sequence[Any]] | None = None,
    verified_jumps: Mapping[str, set[str]] | None = None,
) -> list[RelativeStrengthRating]:
    """Fred's exact scorer/rank on Yahoo auto_adjust=True input prices.

    Technical stock/benchmark lines remain separate and may use the shared
    OHLC cache. No extra jump, full-year or calendar-alignment filters modify
    Fred's rating population. Missing sector/industry is filtered by the loader.
    """
    from app.vendor.fred_rs.core import SOURCE_REVISION, relative_strength, percentiles

    benchmark_ticker = benchmark_ticker.strip().upper()
    benchmark = _coerce_close_series(series.get(benchmark_ticker) or [])
    if len(benchmark) < 120:
        return []
    technical = technical_series if technical_series is not None else series
    technical_benchmark = _coerce_close_series(technical.get(benchmark_ticker) or [])
    verified_jumps = verified_jumps or {}
    scored = []
    for ticker, points in series.items():
        ticker = ticker.strip().upper()
        if ticker == benchmark_ticker:
            continue
        close = _coerce_close_series(points)
        if len(close) < 120:
            continue
        score = relative_strength(close, benchmark)
        if not np.isfinite(score) or score >= 590:
            continue
        stock_technical = _coerce_close_series(technical.get(ticker) or [])
        metadata = {}
        if (not technical_benchmark.empty and not stock_technical.empty
            and not _unverified_jump(stock_technical, verified_jumps.get(ticker))
            and not _unverified_jump(technical_benchmark, verified_jumps.get(benchmark_ticker))):
            raw_rs = _build_relative_strength_line(stock_technical, technical_benchmark, normalize_to=None)
            plot_rs = _build_relative_strength_line(stock_technical, technical_benchmark, normalize_to=100.0)
            if raw_rs is not None and plot_rs is not None:
                metadata = _build_metadata(stock_technical, raw_rs, plot_rs)
        metadata.update({
            "rs_rating_model": RS_RATING_MODEL,
            "fred_source_revision": SOURCE_REVISION,
            "rs_rating_basis": "yahoo_auto_adjust_true",
            "fred_windows_closes": [63, 126, 189, 252],
            "fred_price_as_of": close.index[-1].date().isoformat(),
        })
        scored.append({"ticker": ticker, "score": score, "metadata": metadata,
                       "returns": {h: _return_pct(close, n) for h, n in (("3m", 63), ("6m", 126), ("12m", 252))}})
    if not scored:
        return []
    scores = pd.Series({row["ticker"]: row["score"] for row in scored}, dtype=float)
    ranks = percentiles(scores)
    horizon_ranks = {
        h: pd.Series({row["ticker"]: row["returns"][h] for row in scored if row["returns"][h] is not None}, dtype=float).rank(pct=True)
        for h in ("3m", "6m", "12m")
    }
    result = []
    for row in scored:
        ticker = row["ticker"]
        if pd.isna(ranks.loc[ticker]):
            continue
        percentile = int(ranks.loc[ticker])
        metadata = row["metadata"]
        metadata["fred_raw_percentile"] = percentile
        for horizon, hr in horizon_ranks.items():
            if ticker in hr.index:
                metadata[f"rs_{horizon}_percentile"] = float(hr.loc[ticker] * 100)
                metadata[f"rs_{horizon}_rating"] = int(np.clip(round(float(hr.loc[ticker]) * 99), 1, 99))
                metadata[f"rs_{horizon}_universe_size"] = len(hr)
        result.append(RelativeStrengthRating(
            ticker=ticker, date=benchmark.index[-1].date(), rating=max(1, percentile),
            score=float(row["score"]), percentile=float(percentile), method="fred_rs",
            universe_size=len(scores), metadata=metadata,
        ))
    return sorted(result, key=lambda item: (item.rating, item.score), reverse=True)


def _coerce_close_series(points: Sequence[Any]) -> pd.Series:
    values: list[tuple[pd.Timestamp, float]] = []
    for point in points:
        point_date = _point_value(point, "date")
        close = _point_value(point, "close")
        if point_date is None or close is None:
            continue
        timestamp = pd.to_datetime(point_date, errors="coerce")
        if pd.isna(timestamp):
            continue
        close_value = pd.to_numeric(close, errors="coerce")
        if not np.isfinite(close_value) or float(close_value) <= 0:
            continue
        values.append((pd.Timestamp(timestamp).normalize(), float(close_value)))

    if not values:
        return pd.Series(dtype=float)

    index = [item[0] for item in values]
    closes = [item[1] for item in values]
    series = pd.Series(closes, index=pd.DatetimeIndex(index), dtype=float)
    return series[~series.index.duplicated(keep="last")].sort_index().dropna()


def _unverified_jump(series: pd.Series, verified: set[str] | None) -> bool:
    ratios = series / series.shift()
    jumps = ratios.index[(ratios >= 3) | (ratios <= 1 / 3)]
    return any(day.date().isoformat() not in (verified or ()) for day in jumps)


def _build_relative_strength_line(
    stock_close: pd.Series,
    benchmark_close: pd.Series,
    *,
    normalize_to: float | None,
) -> pd.Series | None:
    if stock_close.empty or benchmark_close.empty:
        return None
    common = stock_close.index.intersection(benchmark_close.index)
    if len(common) < 60:
        return None

    stock_common = stock_close.reindex(common)
    benchmark_common = benchmark_close.reindex(common)
    rs_line = (stock_common / benchmark_common).replace([np.inf, -np.inf], np.nan).dropna()
    if rs_line.empty:
        return None

    if normalize_to is not None:
        base = rs_line.iloc[0]
        if pd.notna(base) and base != 0:
            rs_line = rs_line / base * float(normalize_to)

    return rs_line


def _build_metadata(stock_close: pd.Series, raw_rs: pd.Series, plot_rs: pd.Series | None) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "ret_1m_pct": _return_pct(stock_close, 21),
        "ret_3m_pct": _return_pct(stock_close, 63),
        "ret_6m_pct": _return_pct(stock_close, 126),
        "ret_12m_pct": _return_pct(stock_close, 252),
        "excess_return_3m_pct": _return_pct(raw_rs, 63),
        "excess_return_6m_pct": _return_pct(raw_rs, 126),
        "excess_return_12m_pct": _return_pct(raw_rs, 252),
    }
    if plot_rs is None or plot_rs.empty:
        return metadata

    ema21 = plot_rs.ewm(span=21, adjust=False).mean()
    ema50 = plot_rs.ewm(span=50, adjust=False).mean()
    sma50 = plot_rs.rolling(50, min_periods=50).mean()
    sma200 = plot_rs.rolling(200).mean()
    last = float(plot_rs.iloc[-1])
    metadata.update(
        {
            "rs_line_last": last,
            "above_21": _last_bool(plot_rs, ema21),
            "above_50": _last_bool(plot_rs, sma50),
            "above_200": _last_bool(plot_rs, sma200),
            "rs_ema21_last": _last_float(ema21),
            "rs_ema50_last": _last_float(ema50),
            "rs_sma50_last": _last_float(sma50),
            "rs_history": _rs_history(plot_rs, ema21=ema21, ema50=ema50, sma50=sma50),
            "trend_5w": _trend_bool(plot_rs, 25),
            "trend_13w": _trend_bool(plot_rs, 65),
        }
    )
    high_52w = plot_rs.rolling(252, min_periods=50).max().iloc[-1] if len(plot_rs) >= 50 else np.nan
    if pd.notna(high_52w) and float(high_52w) != 0:
        metadata.update(
            {
                "distance_to_high_pct": float((last / float(high_52w) - 1) * 100),
                "near_high_52w": bool(last >= float(high_52w) * 0.97),
                "new_high_52w": bool(last >= float(high_52w) * 0.999),
            }
        )
    return metadata


def _return_pct(series: pd.Series, lookback: int) -> float | None:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) <= lookback:
        return None
    previous = float(clean.iloc[-lookback - 1])
    if previous == 0 or np.isnan(previous):
        return None
    return float((float(clean.iloc[-1]) / previous - 1.0) * 100)


def _last_bool(series: pd.Series, average: pd.Series) -> bool | None:
    if series.empty or average.empty or pd.isna(average.iloc[-1]):
        return None
    return bool(float(series.iloc[-1]) > float(average.iloc[-1]))


def _last_float(series: pd.Series) -> float | None:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return None
    return float(clean.iloc[-1])


def _rs_history(
    plot_rs: pd.Series,
    *,
    ema21: pd.Series,
    ema50: pd.Series,
    sma50: pd.Series,
    limit: int = 370,
) -> list[dict[str, Any]]:
    frame = pd.DataFrame({"rs": plot_rs, "rs_ema21": ema21, "rs_ema50": ema50, "rs_sma50": sma50}).dropna(
        subset=["rs"]
    ).tail(limit)
    history: list[dict[str, Any]] = []
    for timestamp, row in frame.iterrows():
        history.append(
            {
                "date": pd.Timestamp(timestamp).date().isoformat(),
                "rs": _rounded_or_none(row.get("rs")),
                "rs_ema21": _rounded_or_none(row.get("rs_ema21")),
                "rs_ema50": _rounded_or_none(row.get("rs_ema50")),
                "rs_sma50": _rounded_or_none(row.get("rs_sma50")),
            }
        )
    return history


def _rounded_or_none(value: object) -> float | None:
    try:
        if value is None or pd.isna(value):
            return None
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def _trend_bool(series: pd.Series, lookback: int) -> bool | None:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) <= lookback:
        return None
    return bool(float(clean.iloc[-1]) > float(clean.iloc[-lookback - 1]))


def _point_value(point: Any, key: str) -> Any:
    if isinstance(point, Mapping):
        return point.get(key)
    return getattr(point, key, None)
