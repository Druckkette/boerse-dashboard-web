from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
import math
from uuid import uuid4

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Instrument, PriceBar
from app.members import context as members
from app.db.session import SessionLocal


@dataclass(frozen=True)
class PriceBarWrite:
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
class PriceCacheMetadata:
    ticker: str
    latest_date: date | None
    cache_updated_at: datetime | None


class PriceRepositoryUnavailable(RuntimeError):
    pass


class IncompletePriceBasis(RuntimeError):
    pass


def list_verified_price_jumps(tickers: Iterable[str]) -> dict[str, set[str]]:
    try:
        with SessionLocal() as db:
            rows = db.execute(select(Instrument.ticker, Instrument.metadata_json["verified_price_jumps"])
                              .where(Instrument.ticker.in_(list(tickers))))
            return {ticker: set(dates) for ticker, dates in rows if dates}
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def list_suspect_price_bases(*, through: date, limit: int) -> list[tuple[str, str]]:
    query = text("""
        WITH members AS (
            SELECT DISTINCT m.instrument_id FROM universe_members m JOIN universes u ON u.id=m.universe_id
            WHERE u.key='us_common_stocks' AND m.valid_from<=CURRENT_DATE
              AND (m.valid_to IS NULL OR m.valid_to>=CURRENT_DATE)
        ), ordered AS (
            SELECT p.instrument_id, p.date, p.close,
                   lag(p.close) OVER (PARTITION BY p.instrument_id ORDER BY p.date) AS previous_close
            FROM price_bars p JOIN members m USING (instrument_id)
            WHERE p.source='yfinance' AND p.date BETWEEN :start AND :through AND p.close>0
        )
        SELECT i.ticker, coalesce(nullif(i.yahoo_symbol,''), i.ticker) AS yahoo_symbol
        FROM ordered p JOIN instruments i ON i.id=p.instrument_id
        WHERE (p.close >= 1.4 * p.previous_close OR p.previous_close >= 1.4 * p.close)
          AND NOT (coalesce(i.metadata_json->'verified_price_jumps','[]')::jsonb ? p.date::text)
          AND (i.metadata_json->>'price_basis_checked_at' IS NULL
               OR (i.metadata_json->>'price_basis_checked_at')::timestamptz < now() - interval '24 hours')
        GROUP BY i.id
        ORDER BY i.metadata_json->>'price_basis_checked_at' NULLS FIRST, max(p.date) DESC, i.ticker
        LIMIT :limit
    """)
    try:
        with SessionLocal() as db:
            return [tuple(row) for row in db.execute(query, {
                "start": through - timedelta(days=430), "through": through, "limit": limit,
            })]
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def list_instrument_metadata(tickers: Iterable[str]) -> dict[str, dict]:
    clean = {str(ticker).strip().upper() for ticker in tickers if str(ticker).strip()}
    if not clean:
        return {}
    try:
        with SessionLocal() as db:
            return {ticker: dict(metadata or {}) for ticker, metadata in db.execute(
                select(Instrument.ticker, Instrument.metadata_json).where(Instrument.ticker.in_(clean))
            )}
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def save_instrument_metadata(ticker: str, values: dict, *, create_issuer: bool = False) -> None:
    try:
        with SessionLocal() as db:
            instrument = db.scalar(select(Instrument).where(Instrument.ticker == ticker.upper()).with_for_update())
            if instrument is None:
                if not create_issuer:
                    raise ValueError(f"No cached instrument: {ticker}")
                instrument = Instrument(ticker=ticker.upper(), name=ticker.upper(), yahoo_symbol="")
                db.add(instrument)
            if create_issuer:
                instrument.isin, instrument.currency, instrument.asset_class = ticker.upper(), "EUR", "derivative"
            instrument.metadata_json = {**(instrument.metadata_json or {}), **values}
            db.commit()
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def list_price_bars(ticker: str, *, start_date: date | None = None) -> list[PriceBar]:
    clean = ticker.strip().upper()
    try:
        with SessionLocal() as db:
            instrument = db.scalars(select(Instrument).where(Instrument.ticker == clean)).first()
            if instrument is None:
                return []

            query = select(PriceBar).where(PriceBar.instrument_id == instrument.id)
            if start_date is not None:
                query = query.where(PriceBar.date >= start_date)
            rows = db.scalars(query.order_by(PriceBar.date.asc())).all()
            return list(rows)
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def list_price_bars_for_tickers(
    tickers: Iterable[str],
    *,
    start_date: date | None = None,
) -> dict[str, list[PriceBar]]:
    clean_tickers = list(dict.fromkeys(str(ticker).strip().upper() for ticker in tickers if str(ticker).strip()))
    if not clean_tickers:
        return {}
    try:
        with SessionLocal() as db:
            query = (
                select(Instrument.ticker, PriceBar)
                .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                .where(Instrument.ticker.in_(clean_tickers))
            )
            if start_date is not None:
                query = query.where(PriceBar.date >= start_date)
            rows = db.execute(query.order_by(Instrument.ticker.asc(), PriceBar.date.asc())).all()
            result: dict[str, list[PriceBar]] = {ticker: [] for ticker in clean_tickers}
            for ticker, row in rows:
                result.setdefault(str(ticker).upper(), []).append(row)
            return {ticker: values for ticker, values in result.items() if values}
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def inconsistent_yahoo_price():
    return (PriceBar.source == "yfinance") & func.coalesce(or_(
        PriceBar.low > func.least(PriceBar.open, PriceBar.close),
        PriceBar.high < func.greatest(PriceBar.open, PriceBar.close),
        PriceBar.high < PriceBar.low,
    ), False)


def list_inconsistent_yahoo_symbols(*, through: date, limit: int) -> list[tuple[str, str]]:
    try:
        with SessionLocal() as db:
            return [
                (ticker, yahoo_symbol or ticker)
                for ticker, yahoo_symbol in db.execute(
                    select(Instrument.ticker, Instrument.yahoo_symbol)
                    .join(PriceBar, PriceBar.instrument_id == Instrument.id)
                    .where(
                        PriceBar.date.between(through - timedelta(days=7), through),
                        inconsistent_yahoo_price(),
                    )
                    .group_by(Instrument.ticker, Instrument.yahoo_symbol)
                    .order_by(func.max(PriceBar.date).desc(), Instrument.ticker)
                    .limit(limit)
                )
            ]
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def get_latest_price_bar_date(ticker: str) -> date | None:
    return get_latest_price_bar_dates([ticker]).get(ticker.strip().upper())


def get_latest_price_bar_dates(tickers: Iterable[str]) -> dict[str, date | None]:
    clean = {ticker.strip().upper() for ticker in tickers if ticker.strip()}
    if not clean:
        return {}
    latest_date = (
        select(PriceBar.date)
        .where(PriceBar.instrument_id == Instrument.id, PriceBar.close.is_not(None))
        .order_by(PriceBar.date.desc())
        .limit(1)
        .scalar_subquery()
    )
    try:
        with SessionLocal() as db:
            return dict(db.execute(select(Instrument.ticker, latest_date).where(Instrument.ticker.in_(clean))).all())
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def get_price_cache_metadata(ticker: str) -> PriceCacheMetadata | None:
    clean = ticker.strip().upper()
    if not clean:
        return None
    try:
        with SessionLocal() as db:
            row = db.execute(
                select(PriceBar.fetched_at, PriceBar.date)
                .select_from(Instrument)
                .outerjoin(PriceBar, PriceBar.instrument_id == Instrument.id)
                .where(Instrument.ticker == clean)
                .order_by(PriceBar.date.desc().nulls_last(), PriceBar.fetched_at.desc().nulls_last())
                .limit(1)
            ).one_or_none()
            if row is None:
                return None
            updated_at, latest_date = row
            return PriceCacheMetadata(
                ticker=clean,
                latest_date=latest_date,
                cache_updated_at=updated_at,
            )
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc


def upsert_price_bars(
    ticker: str,
    bars: Iterable[PriceBarWrite],
    *,
    source: str = "yfinance",
    yahoo_symbol: str | None = None,
    verified_jump_dates: list[str] | None = None,
) -> int:
    return write_price_bars(ticker, bars, source=source, yahoo_symbol=yahoo_symbol,
                            verified_jump_dates=verified_jump_dates)[0]


def write_price_bars(
    ticker: str,
    bars: Iterable[PriceBarWrite],
    *,
    source: str = "yfinance",
    yahoo_symbol: str | None = None,
    provisional_before: datetime | None = None,
    fill_missing_since: datetime | None = None,
    verified_jump_dates: list[str] | None = None,
) -> tuple[int, bool]:
    """Return the processed bar count and whether the price revision changed."""
    clean = ticker.strip().upper()
    incoming = list(bars)
    if not clean or not incoming:
        return 0, False
    corporate_splits = {}
    for bar in incoming:
        factor = getattr(bar, "split_adjustment_factor", None)
        if factor is not None and (not math.isfinite(factor) or factor <= 0):
            raise ValueError("Invalid quote split adjustment factor")
        ratio = getattr(bar, "stock_split", None)
        if ratio is not None and ratio != 0:
            if not math.isfinite(ratio) or ratio <= 0:
                raise ValueError("Invalid provider stock split")
            corporate_splits[bar.date.isoformat()] = float(ratio)

    try:
        with SessionLocal() as db:
            instrument_query = select(Instrument).where(Instrument.ticker == clean).with_for_update()
            instrument = db.scalar(instrument_query)
            if instrument is None:
                db.execute(insert(Instrument).values(
                    ticker=clean, yahoo_symbol=yahoo_symbol or clean, name=clean, currency="USD",
                ).on_conflict_do_nothing(index_elements=[Instrument.ticker]))
                instrument = db.scalars(instrument_query).one()
            if yahoo_symbol:
                instrument.yahoo_symbol = yahoo_symbol
            fetched_at = datetime.now(UTC)
            if provisional_before is not None and fetched_at >= provisional_before:
                return 0, False
            if fill_missing_since is not None and db.scalar(
                select(PriceBar.id).where(
                    PriceBar.instrument_id == instrument.id,
                    PriceBar.date.in_([bar.date for bar in incoming]),
                    PriceBar.close.is_not(None),
                    PriceBar.fetched_at >= fill_missing_since,
                    ~inconsistent_yahoo_price(),
                ).limit(1)
            ):
                return 0, False
            instrument.updated_at = fetched_at

            fields = ("open", "high", "low", "close", "adj_close", "split_adjustment_factor", "volume")
            columns = [PriceBar.__table__.c[field] for field in fields]
            bars_by_date = {bar.date: bar for bar in incoming}
            dates = sorted(bars_by_date)
            if verified_jump_dates is not None:
                cached_dates = set(db.scalars(select(PriceBar.date).where(
                    PriceBar.instrument_id == instrument.id, PriceBar.source == source,
                )))
                if not cached_dates.issubset(bars_by_date):
                    raise IncompletePriceBasis("Kurscache wurde während der Reparatur erweitert.")
            changed = False
            for offset in range(0, len(dates), 500):
                batch = dates[offset : offset + 500]
                existing = {
                    row[0]: tuple(row[1:])
                    for row in db.execute(
                        select(PriceBar.date, *columns).where(
                            PriceBar.instrument_id == instrument.id,
                            PriceBar.source == source,
                            PriceBar.date.in_(batch),
                        )
                    )
                }
                unchanged_dates = []
                values = []
                for bar_date in batch:
                    prices = tuple(getattr(bars_by_date[bar_date], field, None) for field in fields)
                    if existing.get(bar_date) == prices:
                        unchanged_dates.append(bar_date)
                        continue
                    values.append({
                        "instrument_id": instrument.id,
                        "date": bar_date,
                        "source": source,
                        "fetched_at": fetched_at,
                        **dict(zip(fields, prices, strict=True)),
                    })
                if unchanged_dates:
                    target = members.writable(PriceBar)
                    db.execute(update(target).where(
                        target.c.instrument_id == instrument.id,
                        target.c.source == source,
                        target.c.date.in_(unchanged_dates),
                    ).values(fetched_at=fetched_at))
                if values:
                    changed = True
                    statement = insert(members.writable(PriceBar))
                    db.execute(statement.on_conflict_do_update(
                        index_elements=["instrument_id","date","source"],
                        set_={field: statement.excluded[field] for field in (*fields, "fetched_at")},
                    ), values)

            metadata = dict(instrument.metadata_json or {})
            if verified_jump_dates is not None:
                changed = changed or metadata.get("verified_price_jumps") != verified_jump_dates
                metadata["verified_price_jumps"] = verified_jump_dates
                metadata["reconciled_stock_splits"] = corporate_splits
            if source == "yfinance" and corporate_splits:
                prior_splits = metadata.get("stock_splits", {})
                merged_splits = {**prior_splits, **corporate_splits}
                changed = changed or merged_splits != prior_splits
                metadata["stock_splits"] = merged_splits
                metadata["stock_splits_source"] = "yfinance:corporate_actions"
            metadata["price_checked_at"] = fetched_at.isoformat()
            revision_changed = changed or not metadata.get("price_revision")
            if revision_changed:
                metadata["price_revision"] = str(uuid4())
            instrument.metadata_json = metadata
            db.commit()
            return len(incoming), revision_changed
    except SQLAlchemyError as exc:
        raise PriceRepositoryUnavailable(str(exc)) from exc
