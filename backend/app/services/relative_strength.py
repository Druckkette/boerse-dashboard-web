from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import requests

from app.domain.market.constants import DEFAULT_MARKET_UNIVERSE_TICKERS
from app.domain.stocks.relative_strength import RS_PRICE_BASIS_VERSION, compute_relative_strength_line, compute_relative_strength_ratings
from app.data_sources.rs_csv_client import DEFAULT_RS_CSV_URL, fetch_external_rs_ratings
from app.data_sources.fred_rs_prices import load_fred_price_snapshot
from app.repositories import market as market_repository
from app.repositories import relative_strength as rs_repository
from app.repositories.prices import list_verified_price_jumps
from app.services.market_calendar import completed_us_market_session
from app.repositories import settings as settings_repository
from app.repositories.relative_strength import (
    RelativeStrengthRepositoryUnavailable,
    RsRatingRow,
    RsRatingWrite,
)
from app.schemas import RsLinePoint, RsRatingDetailResponse, RsRatingItem, RsRatingRankingResponse


DEFAULT_RS_BENCHMARK_TICKER = "SPY"
DEFAULT_RS_SOURCE = "computed"
DEFAULT_RS_LOOKBACK_DAYS = 430
SUPPORTED_RS_SOURCES = {"computed", "csv_latest"}
MAX_RS_UNIVERSE_TICKERS = 10_000
MIN_FRED_RATINGS = 4000


def configured_rs_source() -> str:
    try:
        value = settings_repository.read_settings().get("rs_rating_source")
    except settings_repository.SettingsRepositoryUnavailable as exc:
        raise RelativeStrengthRepositoryUnavailable("Zentrale RS-Quelle nicht verfügbar.") from exc
    clean = str(value or DEFAULT_RS_SOURCE).strip().lower()
    return clean if clean in SUPPORTED_RS_SOURCES else DEFAULT_RS_SOURCE


def refresh_selected_relative_strength_ratings(
    *,
    tickers: list[str] | None = None,
    benchmark_ticker: str = DEFAULT_RS_BENCHMARK_TICKER,
    lookback_days: int = DEFAULT_RS_LOOKBACK_DAYS,
    source: str | None = None,
) -> dict:
    selected_source = str(source or configured_rs_source()).strip().lower()
    if selected_source == "csv_latest":
        computed_result = refresh_relative_strength_ratings(
            tickers=tickers,
            benchmark_ticker=benchmark_ticker,
            lookback_days=lookback_days,
            source=DEFAULT_RS_SOURCE,
        )
        try:
            external_result = refresh_external_relative_strength_ratings(tickers=None)
        except (requests.RequestException, RuntimeError) as exc:
            if not computed_result.get("ok") or isinstance(exc, RelativeStrengthRepositoryUnavailable):
                raise
            external_result = {
                "ok": True, "partial": True, "source": "csv_latest", "ratings_count": 0,
                "external_error": f"{type(exc).__name__}: {exc}",
            }
        return {
            **external_result,
            "technical_lines": {
                "ok": bool(computed_result.get("ok")),
                "as_of": computed_result.get("as_of"),
                "ratings_count": computed_result.get("ratings_count", 0),
                "records_written": computed_result.get("records_written", 0),
                "reason": computed_result.get("reason", ""),
            },
        }
    return refresh_relative_strength_ratings(
        tickers=tickers,
        benchmark_ticker=benchmark_ticker,
        lookback_days=lookback_days,
        source=DEFAULT_RS_SOURCE,
    )


def refresh_external_relative_strength_ratings(
    *,
    tickers: list[str] | None = None,
    url: str = DEFAULT_RS_CSV_URL,
) -> dict:
    requested = set(_normalize_tickers(tickers or []))
    rows = fetch_external_rs_ratings(url=url)
    if requested:
        rows = [row for row in rows if row.ticker in requested]
    if not rows:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Die RS CSV enthält keine Ratings für das ausgewählte Universum.",
            "source": "csv_latest",
            "records_written": 0,
        }

    as_of = max(row.as_of for row in rows)
    current = [row for row in rows if row.as_of == as_of]
    universe_size = len(current)
    writes = [
        RsRatingWrite(
            ticker=row.ticker,
            date=row.as_of,
            rating=row.rating,
            score=row.score,
            percentile=float(row.rating),
            method="external_csv",
            source="csv_latest",
            universe_size=universe_size,
            metadata_json={
                "data_as_of": row.as_of.isoformat(),
                "generated_at_utc": row.generated_at,
                "external_source": row.source,
                "external_universe": row.universe,
                "url": url,
            },
        )
        for row in current
    ]
    records_written = rs_repository.upsert_rs_ratings(writes)
    return {
        "ok": True,
        "source": "csv_latest",
        "as_of": as_of.isoformat(),
        "universe_size": universe_size,
        "ratings_count": len(writes),
        "records_seen": len(rows),
        "records_written": records_written,
        "url": url,
    }


def refresh_relative_strength_ratings(
    *,
    tickers: list[str] | None = None,
    benchmark_ticker: str = DEFAULT_RS_BENCHMARK_TICKER,
    lookback_days: int = DEFAULT_RS_LOOKBACK_DAYS,
    source: str = DEFAULT_RS_SOURCE,
) -> dict:
    clean_tickers = _normalize_tickers(tickers or DEFAULT_MARKET_UNIVERSE_TICKERS)
    clean_benchmark = benchmark_ticker.strip().upper() or DEFAULT_RS_BENCHMARK_TICKER
    load_tickers = list(dict.fromkeys([*clean_tickers, clean_benchmark]))
    start_date = date.today() - timedelta(days=max(120, min(2500, lookback_days)))

    through = completed_us_market_session().date
    # Independent fresh histories avoid mixed split/dividend bases in the shared cache.
    snapshot = load_fred_price_snapshot(through)
    series = snapshot.series
    technical_series = market_repository.load_cached_prices(load_tickers, start_date=start_date)
    technical_series = {ticker: [point for point in points if point.date <= through]
                        for ticker, points in technical_series.items()}
    ratings = compute_relative_strength_ratings(
        series, benchmark_ticker=clean_benchmark, technical_series=technical_series,
        verified_jumps=list_verified_price_jumps(load_tickers),
    )
    if len(ratings) < MIN_FRED_RATINGS:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Interner RS-Snapshot unvollständig; bisherige Ratings bleiben erhalten.",
            "benchmark_ticker": clean_benchmark,
            "universe_size": len(clean_tickers),
            "covered_tickers": len(series),
            "records_seen": sum(len(points) for points in series.values()),
            "records_written": 0,
        }

    snapshot_date = max(item.date for item in ratings)
    writes = [
        RsRatingWrite(
            ticker=item.ticker,
            date=snapshot_date,
            rating=item.rating,
            score=item.score,
            percentile=item.percentile,
            method=item.method,
            source=source,
            universe_size=item.universe_size,
            metadata_json={
                **item.metadata,
                "data_as_of": item.date.isoformat(),
                "snapshot_date": snapshot_date.isoformat(),
                "price_basis_version": RS_PRICE_BASIS_VERSION,
                "fred_input_snapshot": snapshot.metadata,
            },
        )
        for item in ratings
    ]
    records_written = rs_repository.upsert_rs_ratings(
        writes, replace_computed_snapshot=source == DEFAULT_RS_SOURCE,
    )
    top = [_row_to_payload(item) for item in rs_repository.list_latest_rs_ratings(limit=10, source=source)]
    return {
        "ok": True,
        "benchmark_ticker": clean_benchmark,
        "source": source,
        "as_of": snapshot_date.isoformat(),
        "universe_size": len(ratings),
        "input_metadata": snapshot.metadata,
        "covered_tickers": len(series),
        "ratings_count": len(ratings),
        "records_seen": sum(len(points) for points in series.values()),
        "records_written": records_written,
        "top": top,
    }


def refresh_relative_strength_line_for_ticker(
    ticker: str,
    *,
    benchmark_ticker: str = DEFAULT_RS_BENCHMARK_TICKER,
    lookback_days: int = DEFAULT_RS_LOOKBACK_DAYS,
) -> dict:
    """Refresh RS-line indicators for one ticker without changing its universe rank."""

    clean_ticker = str(ticker or "").strip().upper()
    clean_benchmark = str(benchmark_ticker or DEFAULT_RS_BENCHMARK_TICKER).strip().upper()
    if not clean_ticker or clean_ticker == clean_benchmark:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Für die technische RS-Linie werden Aktie und separater Benchmark benötigt.",
            "records_written": 0,
        }

    start_date = date.today() - timedelta(days=max(120, min(2500, lookback_days)))
    series = market_repository.load_cached_prices([clean_ticker, clean_benchmark], start_date=start_date)
    verified_jumps = list_verified_price_jumps([clean_ticker, clean_benchmark])
    line = compute_relative_strength_line(
        series.get(clean_ticker) or [],
        series.get(clean_benchmark) or [],
        verified_stock_jumps=verified_jumps.get(clean_ticker),
        verified_benchmark_jumps=verified_jumps.get(clean_benchmark),
    )
    if line is None:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Keine ausreichenden gemeinsamen Kursdaten für Aktie und Benchmark im Price-Cache.",
            "ticker": clean_ticker,
            "benchmark_ticker": clean_benchmark,
            "records_written": 0,
        }

    row = get_stock_rs_rating(clean_ticker)
    if row is None:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Noch kein RS-Rating für den Ticker gespeichert. Zuerst den täglichen RS-Refresh ausführen.",
            "ticker": clean_ticker,
            "benchmark_ticker": clean_benchmark,
            "records_written": 0,
        }

    metadata = {
        **line.metadata,
        "rs_line_data_as_of": line.date.isoformat(),
        "rs_line_benchmark": clean_benchmark,
        "rs_line_price_basis_version": RS_PRICE_BASIS_VERSION,
    }
    records_written = rs_repository.update_rs_line(row, metadata)
    return {
        "ok": records_written > 0,
        "ticker": clean_ticker,
        "benchmark_ticker": clean_benchmark,
        "as_of": line.date.isoformat(),
        "source": row.source,
        "above_21": metadata.get("above_21"),
        "above_50": metadata.get("above_50"),
        "records_written": records_written,
    }


def get_relative_strength_ranking(*, limit: int = 100) -> RsRatingRankingResponse:
    clean_limit = max(1, min(500, limit))
    try:
        selected_source = configured_rs_source()
        total_count, rows = rs_repository.ranked_rs_ratings(
            source=selected_source, limit=clean_limit, session_date=completed_us_market_session().date,
        )
    except RelativeStrengthRepositoryUnavailable:
        total_count = 0
        rows = []

    if not rows:
        return RsRatingRankingResponse(
            as_of=date.today().isoformat(),
            source="missing",
            total_count=total_count,
            limit=clean_limit,
            rows=[],
        )

    return RsRatingRankingResponse(
        as_of=next((row.date for row in rows if row.source == selected_source), rows[0].date).isoformat(),
        source=selected_source,
        total_count=total_count,
        limit=clean_limit,
        rows=[_row_to_schema(row, include_history=False) for row in rows],
    )


def validated_local_rating(row: RsRatingRow | None, *, min_date: date) -> RsRatingRow | None:
    if row is None or row.source != "computed" or row.rating is None or row.date != min_date:
        return None
    meta = row.metadata_json or {}
    if (meta.get("price_basis_version") != RS_PRICE_BASIS_VERSION
            or meta.get("data_as_of") != row.date.isoformat()
            or meta.get("fred_price_as_of") != row.date.isoformat()):
        return None
    return row


def get_stock_rs_rating(ticker: str) -> RsRatingRow | None:
    source = configured_rs_source()
    preferred = rs_repository.get_latest_rs_rating(ticker, source=source, snapshot_only=True)
    if source == "csv_latest":
        if preferred is not None and preferred.rating is not None:
            return preferred
        preferred = rs_repository.get_latest_rs_rating(ticker, source="computed", snapshot_only=True)
    return validated_local_rating(preferred, min_date=completed_us_market_session().date)


def get_relative_strength_for_ticker(ticker: str) -> RsRatingDetailResponse:
    try:
        row = get_stock_rs_rating(ticker)
    except RelativeStrengthRepositoryUnavailable:
        row = None

    if row is None:
        return RsRatingDetailResponse(found=False, source="missing", item=None)
    if row.source != DEFAULT_RS_SOURCE:
        try:
            computed = validated_local_rating(
                rs_repository.get_latest_rs_rating(ticker, source=DEFAULT_RS_SOURCE, snapshot_only=True),
                min_date=completed_us_market_session().date,
            )
        except RelativeStrengthRepositoryUnavailable:
            computed = None
        row = replace(row, metadata_json=rating_metadata(row, computed))
    return RsRatingDetailResponse(found=True, source=row.source, item=_row_to_schema(row, include_history=True))


def rating_metadata(row: RsRatingRow, computed: RsRatingRow | None) -> dict:
    metadata = dict(row.metadata_json or {})
    if row.source == DEFAULT_RS_SOURCE:
        return metadata
    # Older detail refreshes stored unvalidated technical lines inside Fred's row.
    # Keep the rating's provenance and use only newly validated line metadata.
    external = {key: metadata[key] for key in ("data_as_of", "generated_at_utc", "external_source", "external_universe", "url") if key in metadata}
    technical = dict(computed.metadata_json or {}) if computed is not None else {}
    if metadata.get("rs_line_price_basis_version") == RS_PRICE_BASIS_VERSION:
        return {**technical, **metadata}
    return {**technical, **external}


def _row_to_schema(row: RsRatingRow, *, include_history: bool = False) -> RsRatingItem:
    metadata = row.metadata_json or {}
    return RsRatingItem(
        ticker=row.ticker,
        name=row.name,
        date=row.date.isoformat(),
        rating=row.rating,
        score=row.score,
        percentile=row.percentile,
        method=row.method,
        source=row.source,
        universe_size=row.universe_size,
        ret_1m=_float_or_none(metadata.get("ret_1m_pct")),
        ret_3m=_float_or_none(metadata.get("ret_3m_pct")),
        ret_6m=_float_or_none(metadata.get("ret_6m_pct")),
        ret_12m=_float_or_none(metadata.get("ret_12m_pct")),
        excess_return_3m=_float_or_none(metadata.get("excess_return_3m_pct")),
        excess_return_6m=_float_or_none(metadata.get("excess_return_6m_pct")),
        excess_return_12m=_float_or_none(metadata.get("excess_return_12m_pct")),
        near_high_52w=_bool_or_none(metadata.get("near_high_52w")),
        new_high_52w=_bool_or_none(metadata.get("new_high_52w")),
        rs_ema21=_float_or_none(metadata.get("rs_ema21_last")),
        rs_ema50=_float_or_none(metadata.get("rs_ema50_last")),
        rs_history=_rs_history_from_metadata(metadata) if include_history else [],
    )


def _row_to_payload(row: RsRatingRow) -> dict:
    return _row_to_schema(row).model_dump()


def _normalize_tickers(tickers: list[str]) -> list[str]:
    return list(
        dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip())
    )[:MAX_RS_UNIVERSE_TICKERS]


def _float_or_none(value: object) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _bool_or_none(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _rs_history_from_metadata(metadata: dict) -> list[RsLinePoint]:
    raw_history = metadata.get("rs_history")
    if not isinstance(raw_history, list):
        return []
    points: list[RsLinePoint] = []
    for item in raw_history:
        if not isinstance(item, dict):
            continue
        rs = _float_or_none(item.get("rs"))
        date_value = str(item.get("date") or "").strip()
        if not date_value or rs is None:
            continue
        points.append(
            RsLinePoint(
                date=date_value,
                rs=rs,
                rs_ema21=_float_or_none(item.get("rs_ema21")),
                rs_ema50=_float_or_none(item.get("rs_ema50")),
            )
        )
    return points
