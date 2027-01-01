from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import BreadthDaily, Instrument, MarketSnapshot, PriceBar
from app.db.session import SessionLocal


@dataclass(frozen=True)
class MarketPricePoint:
    ticker: str
    date: date
    close: float


@dataclass(frozen=True, slots=True)
class MarketOhlcvPoint:
    ticker: str
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    fetched_at: datetime | None = None
    ohlc_complete: bool = True


@dataclass(frozen=True)
class MarketClosePair:
    """Two canonical, persisted closes for a compact index comparison."""

    ticker: str
    date: date
    close: float
    fetched_at: datetime | None = None


@dataclass(frozen=True)
class BreadthDailyWrite:
    universe: str
    date: date
    advancers: int
    decliners: int
    ad_line: float | None
    mcclellan: float | None
    pct_above_20sma: float | None
    pct_above_50sma: float | None
    pct_above_200sma: float | None
    new_highs: int
    new_lows: int
    metadata_json: dict


@dataclass(frozen=True)
class MarketSnapshotWrite:
    date: date
    ampel_phase: str
    warning_count: int
    breadth_mode: str
    volatility_regime: str
    metrics_json: dict


class MarketRepositoryUnavailable(RuntimeError):
    pass


def load_cached_prices(tickers: Iterable[str], *, start_date: date) -> dict[str, list[MarketPricePoint]]:
    clean_tickers = list(dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip()))
    if not clean_tickers:
        return {}

    try:
        with SessionLocal() as db:
            rows = db.execute(
                select(Instrument.ticker, PriceBar.date, PriceBar.close)
                .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                .where(
                    Instrument.ticker.in_(clean_tickers),
                    PriceBar.date >= start_date,
                    PriceBar.close.is_not(None),
                )
                .order_by(Instrument.ticker.asc(), PriceBar.date.asc())
            ).all()
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc

    series: dict[str, list[MarketPricePoint]] = {ticker: [] for ticker in clean_tickers}
    for ticker, bar_date, close in rows:
        if close is None:
            continue
        series.setdefault(str(ticker), []).append(
            MarketPricePoint(ticker=str(ticker), date=bar_date, close=float(close))
        )
    return {ticker: points for ticker, points in series.items() if points}


def load_latest_close_pairs(tickers: Iterable[str]) -> dict[str, list[MarketClosePair]]:
    """Read a small set of canonical closes for several indices in one query.

    Price bars can exist for more than one provider.  The newest fetched row is
    selected per date, so a duplicate provider row can never become a false
    "previous close".  The home dashboard discards any still-intraday row and
    therefore needs a few recent sessions rather than exactly two rows.
    """
    clean_tickers = list(dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip()))
    if not clean_tickers:
        return {}
    try:
        with SessionLocal() as db:
            canonical_by_date = (
                select(
                    Instrument.ticker.label("ticker"),
                    PriceBar.date.label("date"),
                    PriceBar.close.label("close"),
                    PriceBar.fetched_at.label("fetched_at"),
                    func.row_number()
                    .over(
                        partition_by=(Instrument.ticker, PriceBar.date),
                        order_by=(PriceBar.fetched_at.desc().nulls_last(), PriceBar.id.desc()),
                    )
                    .label("provider_rank"),
                )
                .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                .where(Instrument.ticker.in_(clean_tickers), PriceBar.close.is_not(None))
                .subquery()
            )
            ranked = (
                select(
                    canonical_by_date.c.ticker,
                    canonical_by_date.c.date,
                    canonical_by_date.c.close,
                    canonical_by_date.c.fetched_at,
                    func.row_number()
                    .over(
                        partition_by=canonical_by_date.c.ticker,
                        order_by=canonical_by_date.c.date.desc(),
                    )
                    .label("session_rank"),
                )
                .where(canonical_by_date.c.provider_rank == 1)
                .subquery()
            )
            rows = db.execute(
                select(ranked.c.ticker, ranked.c.date, ranked.c.close, ranked.c.fetched_at)
                .where(ranked.c.session_rank <= 12)
                .order_by(ranked.c.ticker.asc(), ranked.c.date.asc())
                # Read a handful of sessions so callers can discard an intraday
                # row and still obtain two confirmed closes.
            ).all()
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc
    series: dict[str, list[MarketClosePair]] = {ticker: [] for ticker in clean_tickers}
    for row_ticker, bar_date, close, fetched_at in rows:
        if close is not None:
            series.setdefault(str(row_ticker), []).append(
                MarketClosePair(ticker=str(row_ticker), date=bar_date, close=float(close), fetched_at=fetched_at)
            )
    return series


def load_latest_close_pair(ticker: str) -> list[MarketClosePair]:
    """Read recent canonical closes for a single index.

    Kept as a small convenience wrapper for callers that only need one series.
    """
    clean = ticker.strip().upper()
    return load_latest_close_pairs([clean]).get(clean, []) if clean else []


def load_cached_ohlcv(ticker: str, *, start_date: date) -> list[MarketOhlcvPoint]:
    clean = ticker.strip().upper()
    if not clean:
        return []

    try:
        with SessionLocal() as db:
            rows = db.execute(
                select(
                    Instrument.ticker,
                    PriceBar.date,
                    PriceBar.open,
                    PriceBar.high,
                    PriceBar.low,
                    PriceBar.close,
                    PriceBar.volume,
                    PriceBar.fetched_at,
                )
                .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                .where(
                    Instrument.ticker == clean,
                    PriceBar.date >= start_date,
                    PriceBar.close.is_not(None),
                )
                .order_by(PriceBar.date.asc())
            ).all()
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc

    points: list[MarketOhlcvPoint] = []
    for row_ticker, bar_date, open_, high, low, close, volume, fetched_at in rows:
        close_value = float(close)
        points.append(
            MarketOhlcvPoint(
                ticker=str(row_ticker),
                date=bar_date,
                open=float(open_ if open_ is not None else close_value),
                high=float(high if high is not None else close_value),
                low=float(low if low is not None else close_value),
                close=close_value,
                volume=float(volume or 0),
                fetched_at=fetched_at,
                ohlc_complete=(open_ is not None and low is not None and high is not None
                               and 0 < low <= open_ <= high and low <= close_value <= high),
            )
        )
    return points


def load_cached_ohlcv_for_tickers(tickers: Iterable[str], *, start_date: date) -> dict[str, list[MarketOhlcvPoint]]:
    clean_tickers = list(dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip()))
    if not clean_tickers:
        return {}

    try:
        with SessionLocal() as db:
            rows = db.execute(
                select(
                    Instrument.ticker,
                    PriceBar.date,
                    PriceBar.open,
                    PriceBar.high,
                    PriceBar.low,
                    PriceBar.close,
                    PriceBar.volume,
                    PriceBar.fetched_at,
                )
                .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                .where(
                    Instrument.ticker.in_(clean_tickers),
                    PriceBar.date >= start_date,
                    PriceBar.close.is_not(None),
                )
                .order_by(Instrument.ticker.asc(), PriceBar.date.asc())
                .execution_options(yield_per=4096)
            )
            series: dict[str, list[MarketOhlcvPoint]] = {ticker: [] for ticker in clean_tickers}
            labels = {symbol: symbol for symbol in clean_tickers}
            dates = {}
            for row_ticker, bar_date, open_, high, low, close, volume, fetched_at in rows:
                close_value = float(close)
                symbol = labels[row_ticker]
                series[symbol].append(
                    MarketOhlcvPoint(
                        ticker=symbol,
                        date=dates.setdefault(bar_date, bar_date),
                        open=float(open_ if open_ is not None else close_value),
                        high=float(high if high is not None else close_value),
                        low=float(low if low is not None else close_value),
                        close=close_value,
                        volume=float(volume or 0),
                        fetched_at=fetched_at,
                        ohlc_complete=(open_ is not None and low is not None and high is not None
                                       and 0 < low <= open_ <= high and low <= close_value <= high),
                    )
                )
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc

    return {ticker: points for ticker, points in series.items() if points}


def upsert_breadth_daily(points: Iterable[BreadthDailyWrite], *, snapshot=None, job_id="") -> int:
    incoming = list(points)
    if not incoming:
        return 0

    try:
        with SessionLocal() as db:
            if snapshot is not None:
                from sqlalchemy import text
                db.execute(text("SELECT pg_advisory_xact_lock(7748125)"))
                if job_id:
                    from app.db.models import Job
                    if db.scalar(select(Job.status).where(Job.job_id == job_id).with_for_update()) != "running":
                        raise MarketRepositoryUnavailable("Veröffentlichung abgebrochen.")
                latest = db.scalar(select(BreadthDaily).where(BreadthDaily.universe == incoming[-1].universe)
                                   .order_by(BreadthDaily.date.desc()).limit(1))
                if latest and (latest.date > snapshot.date or (latest.date == snapshot.date and
                        (latest.metadata_json or {}).get("observed_at", "") > incoming[-1].metadata_json.get("observed_at", ""))):
                    raise MarketRepositoryUnavailable("Ein neuerer Marktstand wurde bereits veröffentlicht.")
                prior = db.scalar(select(BreadthDaily).where(BreadthDaily.universe == incoming[0].universe,
                                    BreadthDaily.date < incoming[0].date).order_by(BreadthDaily.date.desc()).limit(1))
                if prior and abs(incoming[0].ad_line - prior.ad_line - incoming[0].advancers + incoming[0].decliners) > 0.001:
                    raise MarketRepositoryUnavailable("Marktbreitenhistorie inzwischen geändert.")
                target = db.scalar(select(MarketSnapshot).where(MarketSnapshot.date == snapshot.date))
                if target is None:
                    target = MarketSnapshot(date=snapshot.date)
                    db.add(target)
                for key in ("ampel_phase", "warning_count", "breadth_mode", "volatility_regime", "metrics_json"):
                    setattr(target, key, getattr(snapshot, key))
                target.generated_at = datetime.now(UTC)
            written = 0
            for point in incoming:
                row = db.scalars(
                    select(BreadthDaily).where(
                        BreadthDaily.universe == point.universe,
                        BreadthDaily.date == point.date,
                    )
                ).first()
                if row is None:
                    row = BreadthDaily(universe=point.universe, date=point.date)
                    db.add(row)
                row.advancers = point.advancers
                row.decliners = point.decliners
                row.ad_line = point.ad_line
                row.mcclellan = point.mcclellan
                row.pct_above_20sma = point.pct_above_20sma
                row.pct_above_50sma = point.pct_above_50sma
                row.pct_above_200sma = point.pct_above_200sma
                row.new_highs = point.new_highs
                row.new_lows = point.new_lows
                row.metadata_json = point.metadata_json
                written += 1
            db.commit()
            return written
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc


def upsert_market_snapshot(snapshot: MarketSnapshotWrite) -> None:
    try:
        with SessionLocal() as db:
            row = db.scalars(select(MarketSnapshot).where(MarketSnapshot.date == snapshot.date)).first()
            if row is None:
                row = MarketSnapshot(date=snapshot.date, ampel_phase=snapshot.ampel_phase)
                db.add(row)
            row.ampel_phase = snapshot.ampel_phase
            row.warning_count = snapshot.warning_count
            row.breadth_mode = snapshot.breadth_mode
            row.volatility_regime = snapshot.volatility_regime
            row.metrics_json = snapshot.metrics_json
            row.generated_at = datetime.now(UTC)
            db.commit()
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc


def list_breadth_daily(universe: str | None = None, *, limit: int = 160) -> list[BreadthDaily]:
    try:
        with SessionLocal() as db:
            query = select(BreadthDaily)
            if universe:
                query = query.where(BreadthDaily.universe == universe)
            rows = db.scalars(query.order_by(BreadthDaily.date.desc()).limit(max(1, min(500, limit)))).all()
            return list(reversed(rows))
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc


def get_latest_market_snapshot() -> MarketSnapshot | None:
    try:
        with SessionLocal() as db:
            return db.scalars(select(MarketSnapshot).order_by(MarketSnapshot.date.desc()).limit(1)).first()
    except SQLAlchemyError as exc:
        raise MarketRepositoryUnavailable(str(exc)) from exc
