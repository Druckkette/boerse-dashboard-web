from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Instrument, RsRating
from app.db.session import SessionLocal
from app.domain.stocks.relative_strength import RS_PRICE_BASIS_VERSION


@dataclass(frozen=True)
class RsRatingWrite:
    ticker: str
    date: date
    rating: int
    score: float
    percentile: float
    method: str
    source: str
    universe_size: int
    metadata_json: dict


@dataclass(frozen=True)
class RsRatingRow:
    ticker: str
    name: str
    date: date
    rating: int | None
    score: float | None
    percentile: float | None
    method: str
    source: str
    universe_size: int
    metadata_json: dict


class RelativeStrengthRepositoryUnavailable(RuntimeError):
    pass


def upsert_rs_ratings(rows: list[RsRatingWrite], *, clear_computed_for: list[str] | None = None,
                      replace_computed_snapshot: bool = False) -> int:
    incoming = [row for row in rows if row.ticker.strip()]
    if not incoming:
        return 0

    try:
        with SessionLocal() as db:
            tickers = list(dict.fromkeys(row.ticker.strip().upper() for row in incoming))
            instruments = db.scalars(select(Instrument).where(Instrument.ticker.in_(tickers))).all()
            by_ticker = {instrument.ticker.upper(): instrument for instrument in instruments}

            missing = sorted(set(tickers) - by_ticker.keys())
            for start in range(0, len(missing), 500):
                batch = missing[start : start + 500]
                instruments_insert = insert(Instrument).values([
                    {"ticker": ticker, "yahoo_symbol": ticker, "name": ticker, "currency": "USD"}
                    for ticker in batch
                ])
                db.execute(instruments_insert.on_conflict_do_nothing(index_elements=[Instrument.ticker]))
                for instrument in db.scalars(select(Instrument).where(Instrument.ticker.in_(batch))):
                    by_ticker[instrument.ticker] = instrument

            # Keep the last value for duplicate keys and take locks in a stable order.
            by_key = {}
            for item in incoming:
                instrument_id = by_ticker[item.ticker.strip().upper()].id
                key = (instrument_id, item.date, item.source)
                by_key[key] = {
                    "instrument_id": instrument_id,
                    "date": item.date,
                    "source": item.source,
                    "rating": item.rating,
                    "score": item.score,
                    "percentile": item.percentile,
                    "method": item.method,
                    "universe_size": item.universe_size,
                    "metadata_json": item.metadata_json,
                }

            values = [by_key[key] for key in sorted(by_key)]
            fields = ("rating", "score", "percentile", "method", "universe_size", "metadata_json")
            for start in range(0, len(values), 500):
                statement = insert(RsRating).values(values[start : start + 500])
                updates = {field: statement.excluded[field] for field in fields}
                db.execute(statement.on_conflict_do_update(
                    constraint="uq_rs_rating",
                    set_=updates,
                    where=or_(*(RsRating.__table__.c[field].is_distinct_from(value)
                                for field, value in updates.items())),
                ))

            if replace_computed_snapshot:
                if any(row.source != "computed" or row.date != incoming[0].date for row in incoming):
                    raise ValueError("Computed replacement requires one complete date/source snapshot")
                db.execute(delete(RsRating).where(
                    RsRating.source == "computed", RsRating.date == incoming[0].date,
                    RsRating.instrument_id.not_in([key[0] for key in by_key]),
                ))
            elif clear_computed_for:
                published = {row.ticker for row in incoming}
                omitted = set(clear_computed_for) - published
                if omitted:
                    db.execute(delete(RsRating).where(
                        RsRating.source == "computed", RsRating.date == incoming[0].date,
                        RsRating.instrument_id.in_(select(Instrument.id).where(Instrument.ticker.in_(omitted))),
                    ))

            db.commit()
            return len(incoming)
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def list_latest_rs_ratings(*, limit: int = 100, source: str | None = None) -> list[RsRatingRow]:
    try:
        with SessionLocal() as db:
            latest_query = select(func.max(RsRating.date))
            if source:
                latest_query = latest_query.where(RsRating.source == source)
            if source == "computed":
                latest_query = latest_query.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
            latest_date = db.scalar(latest_query)
            if latest_date is None:
                return []

            query = (
                select(RsRating, Instrument)
                .join(Instrument, Instrument.id == RsRating.instrument_id)
                .where(RsRating.date == latest_date)
            )
            if source:
                query = query.where(RsRating.source == source)
            if source == "computed":
                query = query.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                query = query.where(
                    RsRating.metadata_json["fred_price_as_of"].as_string() == latest_date.isoformat(),
                    RsRating.metadata_json["data_as_of"].as_string() == latest_date.isoformat(),
                )
            rows = db.execute(
                query.order_by(RsRating.rating.desc().nullslast(), RsRating.score.desc().nullslast()).limit(
                    max(1, min(500, limit))
                )
            ).all()
            return [_row_to_dataclass(rating, instrument) for rating, instrument in rows]
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def count_latest_rs_ratings(*, source: str | None = None) -> int:
    try:
        with SessionLocal() as db:
            latest_query = select(func.max(RsRating.date))
            if source:
                latest_query = latest_query.where(RsRating.source == source)
            if source == "computed":
                latest_query = latest_query.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
            latest_date = db.scalar(latest_query)
            if latest_date is None:
                return 0

            count_query = select(func.count()).select_from(RsRating).where(RsRating.date == latest_date)
            if source:
                count_query = count_query.where(RsRating.source == source)
            if source == "computed":
                count_query = count_query.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                count_query = count_query.where(
                    RsRating.metadata_json["fred_price_as_of"].as_string() == latest_date.isoformat(),
                    RsRating.metadata_json["data_as_of"].as_string() == latest_date.isoformat(),
                )
            return int(db.scalar(count_query) or 0)
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def valid_computed_for_session(session_date: date):
    return (
        (RsRating.source == "computed") & (RsRating.date == session_date)
        & (RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
        & (RsRating.metadata_json["data_as_of"].as_string() == session_date.isoformat())
        & (RsRating.metadata_json["fred_price_as_of"].as_string() == session_date.isoformat())
    )


def ranked_rs_ratings(*, source: str, limit: int, session_date: date) -> tuple[int, list[RsRatingRow]]:
    if source != "csv_latest":
        return count_latest_rs_ratings(source=source), list_latest_rs_ratings(limit=limit, source=source)

    # Select one rating per instrument before ordering and limiting the combined ranking.
    latest_csv = select(func.max(RsRating.date)).where(RsRating.source == "csv_latest").correlate(None).scalar_subquery()
    csv = (RsRating.source == "csv_latest") & (RsRating.date == latest_csv)
    local = valid_computed_for_session(session_date)
    candidates = select(
        RsRating.id, RsRating.rating, RsRating.score, RsRating.instrument_id,
        func.row_number().over(
            partition_by=RsRating.instrument_id, order_by=(RsRating.source == "csv_latest").desc(),
        ).label("priority"),
    ).where(RsRating.rating.is_not(None), or_(csv, local)).subquery()
    ranked = (
        select(candidates.c.id, func.count().over().label("total"))
        .where(candidates.c.priority == 1)
        .order_by(candidates.c.rating.desc(), candidates.c.score.desc().nullslast(), candidates.c.instrument_id)
        .limit(max(1, min(500, limit))).subquery()
    )
    query = (
        select(RsRating, Instrument, ranked.c.total)
        .join(ranked, ranked.c.id == RsRating.id)
        .join(Instrument, Instrument.id == RsRating.instrument_id)
        .order_by(RsRating.rating.desc(), RsRating.score.desc().nullslast(), RsRating.instrument_id)
    )
    try:
        with SessionLocal() as db:
            rows = db.execute(query).all()
            return (int(rows[0].total) if rows else 0), [_row_to_dataclass(r, i) for r, i, _ in rows]
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def update_rs_line(row: RsRatingRow, metadata: dict) -> int:
    try:
        with SessionLocal() as db:
            rating = db.scalar(select(RsRating).join(Instrument, Instrument.id == RsRating.instrument_id)
                               .where(Instrument.ticker == row.ticker, RsRating.source == row.source,
                                      RsRating.date == row.date).with_for_update(of=RsRating))
            if rating is None:
                return 0
            rating.metadata_json = {**(rating.metadata_json or {}), **metadata}
            db.commit()
            return 1
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def get_latest_rs_rating(ticker: str, *, source: str | None = None, snapshot_only: bool = False) -> RsRatingRow | None:
    clean = ticker.strip().upper()
    if not clean:
        return None

    try:
        with SessionLocal() as db:
            query = (
                select(RsRating, Instrument)
                .join(Instrument, Instrument.id == RsRating.instrument_id)
                .where(Instrument.ticker == clean)
            )
            if source:
                query = query.where(RsRating.source == source)
                if source == "computed":
                    query = query.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                if snapshot_only:
                    latest = select(func.max(RsRating.date)).where(RsRating.source == source)
                    if source == "computed":
                        latest = latest.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                    latest = latest.correlate(None).scalar_subquery()
                    query = query.where(RsRating.date == latest)
            row = db.execute(query.order_by(RsRating.date.desc()).limit(1)).first()
            if row is None:
                return None
            rating, instrument = row
            return _row_to_dataclass(rating, instrument)
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def get_latest_rs_ratings_for_tickers(
    tickers: list[str],
    *,
    source: str | None = None,
    snapshot_only: bool = False,
) -> dict[str, RsRatingRow]:
    clean_tickers = list(dict.fromkeys(str(ticker).strip().upper() for ticker in tickers if str(ticker).strip()))
    if not clean_tickers:
        return {}

    try:
        with SessionLocal() as db:
            # Fetch one indexed row per instrument instead of sorting all historical
            # RS rows (whose metadata contains the complete relative-strength series).
            latest_id = (
                select(RsRating.id)
                .where(RsRating.instrument_id == Instrument.id)
                .order_by(RsRating.date.desc())
                .limit(1)
                .correlate(Instrument)
            )
            if source:
                latest_id = latest_id.where(RsRating.source == source)
                if source == "computed":
                    latest_id = latest_id.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                if snapshot_only:
                    latest = select(func.max(RsRating.date)).where(RsRating.source == source)
                    if source == "computed":
                        latest = latest.where(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                    latest = latest.correlate(None).scalar_subquery()
                    latest_id = latest_id.where(RsRating.date == latest)
            query = (
                select(RsRating, Instrument)
                .select_from(Instrument)
                .join(RsRating, RsRating.id == latest_id.scalar_subquery())
                .where(Instrument.ticker.in_(clean_tickers))
                .order_by(Instrument.ticker.asc())
            )
            rows = db.execute(query).all()
            latest: dict[str, RsRatingRow] = {}
            for rating, instrument in rows:
                ticker = str(instrument.ticker or "").upper()
                if ticker and ticker not in latest:
                    latest[ticker] = _row_to_dataclass(rating, instrument)
            return latest
    except SQLAlchemyError as exc:
        raise RelativeStrengthRepositoryUnavailable(str(exc)) from exc


def _row_to_dataclass(row: RsRating, instrument: Instrument) -> RsRatingRow:
    return RsRatingRow(
        ticker=instrument.ticker,
        name=instrument.name or instrument.ticker,
        date=row.date,
        rating=row.rating,
        score=row.score,
        percentile=row.percentile,
        method=row.method or "",
        source=row.source or "",
        universe_size=row.universe_size,
        metadata_json=row.metadata_json or {},
    )
