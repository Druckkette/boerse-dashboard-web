from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache

from sqlalchemy import exists, func, select, text
from app.members import context as member_context
from sqlalchemy.exc import SQLAlchemyError

from app.repositories.prices import inconsistent_yahoo_price
from app.domain.stocks.relative_strength import RS_PRICE_BASIS_VERSION
from app.domain.stocks.instrument_type import classify_instrument
from app.db.models import (
    AppSetting,
    BreadthDaily,
    EarningsEvent,
    FundamentalSnapshot,
    Institutional13FTrend,
    Instrument,
    MarketSnapshot,
    Position,
    PriceBar,
    RsRating,
    SellRankingSnapshot,
    Universe,
    UniverseMember,
)
from app.db.session import SessionLocal
from app.domain.market.constants import (
    DEFAULT_MARKET_UNIVERSE_KEY,
    MARKET_CORE_PRICE_TICKERS,
    MARKET_INDEX_FALLBACK_TICKERS,
    MARKET_TREND_BENCHMARK,
    SECTOR_ETF_TICKERS,
)
from app.domain.market.volatility import VOLATILITY_TICKERS
from app.schemas import FreshnessResponse, ServiceFreshness
from app.services.market_calendar import (
    ExpectedMarketSession,
    completed_us_market_session,
    expected_us_market_session,
    previous_us_market_session_date,
)


MIN_PRICE_COVERAGE = 0.95
TARGET_PRICE_COVERAGE = 0.99
MIN_BREADTH_COVERAGE = 0.95
INTRADAY_BREADTH_MAX_AGE = timedelta(hours=1)
MIN_RS_COVERAGE = 0.95
MIN_EXTERNAL_RS_RATINGS = 4000
MAX_TRACKED_FUNDAMENTAL_LAG_DAYS = 14
REQUIRED_MARKET_HELPER_TICKERS = list(
    dict.fromkeys([*MARKET_CORE_PRICE_TICKERS, *VOLATILITY_TICKERS, *SECTOR_ETF_TICKERS])
)


def get_freshness() -> FreshnessResponse:
    now = datetime.now(UTC)
    return FreshnessResponse(generated_at=now, services=_cache_freshness(now))


def required_quote_fetch(session: ExpectedMarketSession, *, now: datetime | None = None) -> datetime:
    boundary = session.open_at if session.phase == "intraday" else session.close_at
    if boundary and session.phase == "intraday" and now is not None:
        boundary = max(boundary, now - INTRADAY_BREADTH_MAX_AGE)
    return boundary or datetime.combine(session.date, time.max, tzinfo=UTC)


def current_price_tickers(tickers: list[str], *, session: ExpectedMarketSession, now: datetime | None = None) -> set[str]:
    with SessionLocal() as db:
        return set(db.scalars(
            select(Instrument.ticker)
            .join(PriceBar, PriceBar.instrument_id == Instrument.id)
            .where(
                Instrument.ticker.in_(tickers),
                PriceBar.date == session.date,
                PriceBar.close.is_not(None),
                ~inconsistent_yahoo_price(),
                PriceBar.fetched_at >= required_quote_fetch(session, now=now),
            )
            .distinct()
        ))


def breadth_snapshot_is_current(day: date, metadata: dict, session: ExpectedMarketSession, now: datetime) -> bool:
    if day != session.date:
        return False
    if not metadata.get("session_phase") or not metadata.get("quote_cutoff"):
        return False
    if metadata.get("session_phase") != "intraday":
        return session.phase != "intraday"
    if session.phase != "intraday":
        return False
    try:
        observed = datetime.fromisoformat(metadata.get("observed_at") or "")
        quote_cutoff = datetime.fromisoformat(metadata.get("quote_cutoff") or "")
    except (TypeError, ValueError):
        return False
    return (observed.tzinfo is not None and quote_cutoff.tzinfo is not None
            and required_quote_fetch(session, now=now) <= quote_cutoff <= observed <= now)


def _cache_freshness(now: datetime) -> list[ServiceFreshness]:
    expected_session = expected_us_market_session(now)
    try:
        with SessionLocal() as db:
            latest_market_snapshot = db.scalar(select(func.max(MarketSnapshot.date)))
            latest_13f = db.scalar(
                select(func.max(Institutional13FTrend.report_period)).where(
                    Institutional13FTrend.manager_cik == "AGGREGATE"
                )
            )
            coverage_13f = _institutional_13f_coverage(db, now)
            prices = _price_universe_freshness(db, now, expected_session)
            breadth = _breadth_freshness(db, now, expected_session)
            relative_strength = _relative_strength_freshness(db, now, expected_session)
            trend_benchmark = _trend_benchmark_freshness(db, now)
            tracked_fundamentals = _tracked_fundamentals_freshness(db, now)
            latest_earnings_calendar = db.scalar(select(func.max(EarningsEvent.fetched_at)))
            latest_earnings_source = db.scalar(
                select(EarningsEvent.source)
                .order_by(EarningsEvent.fetched_at.desc())
                .limit(1)
            )
            latest_sell_ranking = db.scalar(select(func.max(SellRankingSnapshot.generated_at)))
            sell_ranking_count = int(
                db.scalar(select(func.count()).select_from(SellRankingSnapshot)) or 0
            )
    except SQLAlchemyError:
        return [
            _missing("prices"),
            _missing("market_snapshot"),
            _missing("trend_benchmark"),
            _missing("market_breadth"),
            _missing("relative_strength"),
            _missing("fundamentals_tracked"),
            _missing("earnings_calendar"),
            _missing("institutional_13f"),
            _missing("sell_ranking"),
        ]

    return [
        prices,
        _session_date_freshness(
            now,
            "market_snapshot",
            latest_market_snapshot,
            expected_session=expected_session,
            detail="Gespeicherter MarketSnapshot für Marktstatus und Signalübersicht.",
        ),
        trend_benchmark,
        breadth,
        relative_strength,
        tracked_fundamentals,
        _datetime_freshness(
            now,
            "earnings_calendar",
            latest_earnings_calendar,
            max_lag_minutes=_earnings_schedule_lag_minutes(now),
            detail=(
                "Earnings-Kalender"
                + (f" ({_provider_label(latest_earnings_source)})" if latest_earnings_source else "")
                + " für gezielte Fundamental-Updates rund um Berichtstermine."
            ),
            metadata={
                "expected_interval": "twice_daily",
                "source": latest_earnings_source or "",
            },
        ),
        _institutional_13f_freshness(now, latest_13f, coverage=coverage_13f),
        _sell_ranking_freshness(
            now,
            latest_sell_ranking,
            sell_ranking_count,
            expected_session=expected_session,
        ),
    ]


def _sell_ranking_freshness(
    now: datetime,
    latest: datetime | None,
    position_count: int,
    *,
    expected_session: ExpectedMarketSession,
) -> ServiceFreshness:
    detail = f"Vorberechneter Verkaufsmonitor-Snapshot für {position_count} Positionen."
    metadata = {
        "position_count": position_count,
        "expected_interval": "per_market_session",
        **_session_metadata(expected_session),
    }
    if latest is None:
        return _missing("sell_ranking", detail=detail, metadata=metadata)

    generated_at = _as_utc(latest)
    lag_minutes = _lag_minutes(now, generated_at)
    if expected_session.phase == "intraday":
        is_fresh = (
            generated_at >= expected_session.open_at
            if expected_session.open_at is not None
            else generated_at.date() >= expected_session.date
        )
    elif expected_session.close_at is not None:
        is_fresh = generated_at >= expected_session.close_at
    else:
        is_fresh = generated_at.date() >= expected_session.date

    return ServiceFreshness(
        name="sell_ranking",
        status="fresh" if is_fresh else "stale",
        as_of=generated_at.isoformat(),
        lag_minutes=lag_minutes,
        detail=detail,
        metadata=metadata,
    )


def _provider_label(source: str) -> str:
    return "FMP" if source.lower() == "fmp" else source.title()


def _price_universe_freshness(
    db,
    now: datetime,
    expected_session: ExpectedMarketSession,
) -> ServiceFreshness:
    universe_id = db.scalar(select(Universe.id).where(Universe.key == DEFAULT_MARKET_UNIVERSE_KEY))
    if universe_id is None:
        latest = db.scalar(select(func.max(PriceBar.date)).where(PriceBar.close.is_not(None), ~inconsistent_yahoo_price()))
        return _session_date_freshness(
            now,
            "prices",
            latest,
            expected_session=expected_session,
            detail="Aktives Aktienuniversum fehlt; nur das maximale Price-Bar-Datum kann geprüft werden.",
            metadata={"coverage_available": False},
        )

    membership_date = max(expected_session.date, now.date())
    active_member_filter = (
        UniverseMember.universe_id == universe_id,
        UniverseMember.valid_from <= membership_date,
        (UniverseMember.valid_to.is_(None)) | (UniverseMember.valid_to >= membership_date),
    )
    expected_count = int(
        db.scalar(
            select(func.count(func.distinct(UniverseMember.instrument_id))).where(
                *active_member_filter
            )
        )
        or 0
    )
    current_count = int(
        db.scalar(
            select(func.count(func.distinct(UniverseMember.instrument_id))).where(
                *active_member_filter,
                exists(
                    select(PriceBar.id).where(
                        PriceBar.instrument_id == UniverseMember.instrument_id,
                        PriceBar.date >= expected_session.date,
                        PriceBar.close.is_not(None),
                        ~inconsistent_yahoo_price(),
                        PriceBar.fetched_at >= required_quote_fetch(expected_session, now=now),
                    )
                ),
            )
        )
        or 0
    )
    latest = (
        expected_session.date
        if current_count
        else db.scalar(select(func.max(PriceBar.date)).where(PriceBar.close.is_not(None), ~inconsistent_yahoo_price()))
    )
    coverage = current_count / expected_count if expected_count else 0.0
    latest_price_date = (
        select(func.max(PriceBar.date))
        .where(
            PriceBar.instrument_id == Instrument.id,
            PriceBar.close.is_not(None),
            ~inconsistent_yahoo_price(),
            (PriceBar.date < expected_session.date) | (PriceBar.fetched_at >= required_quote_fetch(expected_session, now=now)),
        )
        .correlate(Instrument)
        .scalar_subquery()
    )
    core_rows = db.execute(
        select(Instrument.ticker, latest_price_date).where(
            Instrument.ticker.in_(REQUIRED_MARKET_HELPER_TICKERS)
        )
    ).all()
    core_dates = {str(ticker): value for ticker, value in core_rows if value is not None}
    missing_core = [
        ticker
        for ticker in REQUIRED_MARKET_HELPER_TICKERS
        if core_dates.get(ticker) is None or core_dates[ticker] < expected_session.date
    ]
    status = (
        "fresh"
        if latest is not None
        and latest >= expected_session.date
        and coverage >= MIN_PRICE_COVERAGE
        and not missing_core
        else "stale"
    )
    return ServiceFreshness(
        name="prices",
        status=status,
        as_of=latest.isoformat() if latest else "",
        lag_minutes=_date_lag_minutes(now, latest),
        detail=(
            f"Price-Cache {current_count}/{expected_count} aktive Universe-Titel "
            f"für {expected_session.date.isoformat()}; Kernsymbole vollständig: "
            f"{'ja' if not missing_core else 'nein'}."
        ),
        metadata={
            **_session_metadata(expected_session),
            "universe": DEFAULT_MARKET_UNIVERSE_KEY,
            "expected_count": expected_count,
            "current_count": current_count,
            "coverage_ratio": coverage,
            "minimum_coverage_ratio": MIN_PRICE_COVERAGE,
            "target_coverage_ratio": TARGET_PRICE_COVERAGE,
            "target_met": coverage >= TARGET_PRICE_COVERAGE,
            "missing_core_tickers": missing_core,
            "core_dates": {
                ticker: value.isoformat()
                for ticker, value in core_dates.items()
            },
        },
    )


def _breadth_freshness(
    db,
    now: datetime,
    expected_session: ExpectedMarketSession,
) -> ServiceFreshness:
    row = db.scalars(
        select(BreadthDaily)
        .where(BreadthDaily.universe == DEFAULT_MARKET_UNIVERSE_KEY)
        .order_by(BreadthDaily.date.desc())
        .limit(1)
    ).first()
    if row is None:
        return _missing(
            "market_breadth",
            detail="Keine BreadthDaily-Daten für das aktive Aktienuniversum.",
            metadata=_session_metadata(expected_session),
        )
    metadata = dict(row.metadata_json or {})
    coverage = float(metadata.get("coverage_ratio") or 0.0)
    status = (
        "fresh"
        if breadth_snapshot_is_current(row.date, metadata, expected_session, now)
        and coverage >= MIN_BREADTH_COVERAGE
        else "stale"
    )
    return ServiceFreshness(
        name="market_breadth",
        status=status,
        as_of=row.date.isoformat(),
        lag_minutes=_date_lag_minutes(now, row.date),
        detail=(
            f"BreadthDaily für {row.universe}: Coverage {coverage * 100:.1f}% "
            f"am {row.date.isoformat()}."
        ),
        metadata={
            **_session_metadata(expected_session),
            "universe": row.universe,
            "coverage_ratio": coverage,
            "minimum_coverage_ratio": MIN_BREADTH_COVERAGE,
            "loaded_universe": int(metadata.get("loaded_universe") or 0),
            "universe_size": int(metadata.get("universe_size") or 0),
            "observed_at": metadata.get("observed_at"),
        },
    )


def _relative_strength_freshness(
    db,
    now: datetime,
    expected_session: ExpectedMarketSession,
) -> ServiceFreshness:
    source = _configured_rs_source(db)
    valid_source = [RsRating.source == source]
    if source == "computed":
        valid_source.append(RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
    latest = db.scalar(select(func.max(RsRating.date)).where(*valid_source))
    if latest is None:
        return _missing(
            "relative_strength",
            detail=f"Keine RS-Ratings für die gewählte Quelle {source}.",
            metadata={**_session_metadata(expected_session), "source": source},
        )
    if source == "computed":
        valid_source.extend([
            RsRating.metadata_json["fred_price_as_of"].as_string() == latest.isoformat(),
            RsRating.metadata_json["data_as_of"].as_string() == latest.isoformat(),
        ])
    count = int(
        db.scalar(
            select(func.count()).select_from(RsRating).where(
                *valid_source,
                RsRating.date == latest,
                RsRating.rating.is_not(None),
            )
        )
        or 0
    )
    membership_date = max(expected_session.date, now.date())
    expected_count, matched_count = _rs_universe_counts(db, membership_date, source, latest)
    external_source = source == "csv_latest"
    coverage = matched_count / expected_count if expected_count else 0.0
    if external_source:
        accepted_date = previous_us_market_session_date(expected_session.date)
        coverage_label = f"{coverage * 100:.1f}".replace(".", ",")
        status = (
            "fresh"
            if latest >= accepted_date and count >= MIN_EXTERNAL_RS_RATINGS
            else "stale"
        )
        detail = (
            f"Freds Datei enthält {count} Ratings vom {latest:%d.%m.%Y}. "
            f"Davon gehören {matched_count} zum lokalen Universum mit {expected_count} Titeln "
            f"({coverage_label} %)."
        )
    else:
        status = (
            "fresh"
            if latest == completed_us_market_session(now).date and coverage >= MIN_RS_COVERAGE
            else "stale"
        )
        detail = (
            f"RS-Quelle {source}: {matched_count}/{expected_count} Ratings, "
            f"Coverage {coverage * 100:.1f}%."
        )
    return ServiceFreshness(
        name="relative_strength",
        status=status,
        as_of=latest.isoformat(),
        lag_minutes=_date_lag_minutes(now, latest),
        detail=detail,
        metadata={
            **_session_metadata(expected_session),
            "source": source,
            "ratings_count": count,
            "expected_count": expected_count,
            "matched_universe_count": matched_count,
            "outside_universe_count": count - matched_count,
            "missing_universe_count": expected_count - matched_count,
            "coverage_ratio": coverage,
            "minimum_coverage_ratio": MIN_RS_COVERAGE,
            "minimum_external_ratings": MIN_EXTERNAL_RS_RATINGS,
            "rating_model_version": RS_PRICE_BASIS_VERSION if source == "computed" else None,
            "expected_as_of": completed_us_market_session(now).date.isoformat() if source == "computed" else expected_session.date.isoformat(),
            "coverage_scope": "120_sessions_fred" if source == "computed" else "local_universe",
            "completed_session_as_of": completed_us_market_session(now).date.isoformat(),
            "accepted_external_as_of": (
                previous_us_market_session_date(expected_session.date).isoformat()
                if external_source
                else completed_us_market_session(now).date.isoformat()
            ),
        },
    )


def _rs_universe_counts(db, membership_date: date, source: str, rating_date: date) -> tuple[int, int]:
    eligible = None
    if source == "computed":
        # A deliberately unranked IPO/short history is not a failed RS refresh.
        # Price-cache freshness is reported separately. Require every one of the
        # 120-session minimum used by Fred, allowing shorter IPO histories.
        sessions = (
            select(PriceBar.date)
            .join(Instrument, Instrument.id == PriceBar.instrument_id)
            .where(Instrument.ticker == "SPY", PriceBar.date <= rating_date, PriceBar.close > 0)
            .distinct().order_by(PriceBar.date.desc()).limit(380).subquery()
        )
        eligible = (
            select(PriceBar.instrument_id)
            .where(PriceBar.date.in_(select(sessions.c.date)), PriceBar.close > 0)
            .group_by(PriceBar.instrument_id)
            .having(func.count(func.distinct(PriceBar.date)) >= 120)
        )
    members = (
        select(UniverseMember.instrument_id)
        .join(Universe, Universe.id == UniverseMember.universe_id)
        .where(
            Universe.key == DEFAULT_MARKET_UNIVERSE_KEY,
            UniverseMember.valid_from <= membership_date,
            UniverseMember.valid_to.is_(None) | (UniverseMember.valid_to >= membership_date),
        )
        .distinct()
        .subquery()
    )
    if eligible is not None:
        members = select(members.c.instrument_id).where(members.c.instrument_id.in_(eligible)).subquery()
    expected, matched = db.execute(
        select(func.count(members.c.instrument_id), func.count(RsRating.rating))
        .outerjoin(
            RsRating,
            (RsRating.instrument_id == members.c.instrument_id)
            & (RsRating.date == rating_date) & (RsRating.source == source)
            & (((RsRating.metadata_json["price_basis_version"].as_integer() == RS_PRICE_BASIS_VERSION)
                & (RsRating.metadata_json["fred_price_as_of"].as_string() == rating_date.isoformat())
                & (RsRating.metadata_json["data_as_of"].as_string() == rating_date.isoformat()))
               if source == "computed" else True),
        )
    ).one()
    return expected, matched


def _configured_rs_source(db) -> str:
    if member_context.enabled:
        return db.scalar(text("SELECT source FROM market_rs_config"))
    row = db.get(AppSetting, "runtime")
    value = (row.value_json or {}).get("rs_rating_source") if row is not None else None
    clean = str(value or "computed").strip().lower()
    return clean if clean in {"computed", "csv_latest"} else "computed"


def _date_freshness(
    now: datetime,
    service_name: str,
    latest_date: date | None,
    *,
    max_lag_days: int,
    detail: str = "",
    metadata: dict | None = None,
) -> ServiceFreshness:
    if latest_date is None:
        return _missing(service_name, detail=detail, metadata=metadata)
    as_of_dt = datetime.combine(latest_date, time.min, tzinfo=UTC)
    lag_minutes = _lag_minutes(now, as_of_dt)
    return ServiceFreshness(
        name=service_name,
        status="fresh" if lag_minutes <= max_lag_days * 24 * 60 else "stale",
        as_of=latest_date.isoformat(),
        lag_minutes=lag_minutes,
        detail=detail,
        metadata=metadata or {},
    )


def _institutional_13f_coverage(db, now: datetime) -> dict:
    required = _required_13f_period(now.date())[0]
    members = (select(UniverseMember.ticker).join(Universe, Universe.id == UniverseMember.universe_id)
               .where(Universe.key == DEFAULT_MARKET_UNIVERSE_KEY,
                      UniverseMember.valid_from <= now.date(),
                      UniverseMember.valid_to.is_(None) | (UniverseMember.valid_to >= now.date()))
               .distinct().subquery())
    latest = (select(Institutional13FTrend.ticker,
                     func.max(Institutional13FTrend.report_period).label("period"))
              .where(Institutional13FTrend.manager_cik == "AGGREGATE")
              .group_by(Institutional13FTrend.ticker).subquery())
    rows = db.execute(select(members.c.ticker, latest.c.period)
                      .outerjoin(latest, latest.c.ticker == members.c.ticker)
                      .order_by(members.c.ticker)).all()
    missing = [ticker for ticker, period in rows if period is None]
    stale = [ticker for ticker, period in rows if period is not None and period < required]
    return {"coverage_available": bool(rows), "expected_count": len(rows),
            "current_count": len(rows) - len(missing) - len(stale),
            "missing_count": len(missing), "stale_count": len(stale),
            "missing_sample": missing[:50], "stale_sample": stale[:50]}


def _institutional_13f_freshness(
    now: datetime,
    latest_period: date | None,
    *, coverage: dict | None = None,
) -> ServiceFreshness:
    required_period, next_period, next_due_date = _required_13f_period(now.date())
    detail = (
        f"Erwartetes 13F-Quartal: {required_period:%d.%m.%Y}. "
        f"Einreichungsfrist für {next_period:%d.%m.%Y}: {next_due_date:%d.%m.%Y}."
    )
    metadata = {
        "expected_interval": "quarterly",
        "required_report_period": required_period.isoformat(),
        "next_report_period": next_period.isoformat(),
        "next_due_date": next_due_date.isoformat(),
        "report_period_current": bool(latest_period and latest_period >= required_period),
    }
    if coverage is not None:
        metadata.update(coverage)
        metadata["coverage_complete"] = coverage["current_count"] == coverage["expected_count"]
        detail += f" Aktuelles 13F für {coverage['current_count']} von {coverage['expected_count']} Aktien; {coverage['missing_count']} ohne zugeordneten Bestand, {coverage['stale_count']} mit älterer Periode."
    if latest_period is None:
        return _missing("institutional_13f", detail=detail, metadata=metadata)
    return ServiceFreshness(
        name="institutional_13f",
        status="fresh" if latest_period >= required_period and (coverage is None or coverage["current_count"] == coverage["expected_count"]) else "stale",
        as_of=latest_period.isoformat(),
        lag_minutes=_date_lag_minutes(now, latest_period),
        detail=detail,
        metadata=metadata,
    )


@lru_cache(maxsize=64)
def _13f_due_date(period: date) -> date:
    # SEC FAQ 25: a weekend or federal holiday moves the deadline to the next
    # business day, e.g. 2026-09-30 -> 2026-11-16, not Saturday 2026-11-14.
    from pandas.tseries.holiday import USFederalHolidayCalendar
    deadline = period + timedelta(days=45)
    holidays = {day.date() for day in USFederalHolidayCalendar().holidays(
        start=deadline, end=deadline + timedelta(days=7))}
    while deadline.weekday() >= 5 or deadline in holidays:
        deadline += timedelta(days=1)
    return deadline


def _required_13f_period(today: date) -> tuple[date, date, date]:
    completed_period = _latest_completed_quarter_end(today)
    due_date = _13f_due_date(completed_period)
    required_period = (
        completed_period
        if today > due_date
        else _previous_quarter_end(completed_period)
    )
    return required_period, completed_period, due_date


def _latest_completed_quarter_end(today: date) -> date:
    quarter = (today.month - 1) // 3 + 1
    quarter_end_month = quarter * 3
    quarter_end = date(
        today.year,
        quarter_end_month,
        31 if quarter_end_month in {3, 12} else 30,
    )
    return quarter_end if today >= quarter_end else _previous_quarter_end(quarter_end)


def _previous_quarter_end(period: date) -> date:
    if period.month == 3:
        return date(period.year - 1, 12, 31)
    previous_month = period.month - 3
    return date(
        period.year,
        previous_month,
        31 if previous_month in {3, 12} else 30,
    )


def _session_date_freshness(
    now: datetime,
    service_name: str,
    latest_date: date | None,
    *,
    expected_session: ExpectedMarketSession,
    detail: str = "",
    metadata: dict | None = None,
) -> ServiceFreshness:
    if latest_date is None:
        return _missing(
            service_name,
            detail=detail,
            metadata={**_session_metadata(expected_session), **(metadata or {})},
        )
    return ServiceFreshness(
        name=service_name,
        status="fresh" if latest_date >= expected_session.date else "stale",
        as_of=latest_date.isoformat(),
        lag_minutes=_date_lag_minutes(now, latest_date),
        detail=detail,
        metadata={**_session_metadata(expected_session), **(metadata or {})},
    )


def _datetime_freshness(
    now: datetime,
    service_name: str,
    value: datetime | None,
    *,
    max_lag_minutes: int,
    detail: str = "",
    metadata: dict | None = None,
) -> ServiceFreshness:
    if value is None:
        return _missing(service_name, detail=detail, metadata=metadata)
    as_of = _as_utc(value)
    lag_minutes = _lag_minutes(now, as_of)
    return ServiceFreshness(
        name=service_name,
        status="fresh" if lag_minutes <= max_lag_minutes else "stale",
        as_of=as_of.isoformat(),
        lag_minutes=lag_minutes,
        detail=detail,
        metadata=metadata or {},
    )


def _earnings_schedule_lag_minutes(now: datetime) -> int:
    from zoneinfo import ZoneInfo
    from datetime import time

    local = _as_utc(now).astimezone(ZoneInfo("Europe/Berlin"))
    slots = [
        datetime.combine(local.date() - timedelta(days=offset), time(hour, minute), tzinfo=local.tzinfo)
        for offset in range(8) for hour, minute in ((15, 50), (22, 20))
        if (local.date() - timedelta(days=offset)).weekday() < 5
    ]
    last_due = max(slot for slot in slots if slot <= local - timedelta(minutes=30))
    return int((_as_utc(now) - last_due.astimezone(UTC)).total_seconds() / 60) + 30


def _trend_benchmark_freshness(db, now: datetime) -> ServiceFreshness:
    expected_session = expected_us_market_session(now)
    candidates = [MARKET_TREND_BENCHMARK, *MARKET_INDEX_FALLBACK_TICKERS.get(MARKET_TREND_BENCHMARK, [])]
    rows = db.execute(
        select(Instrument.ticker, func.max(PriceBar.date))
        .join(PriceBar, PriceBar.instrument_id == Instrument.id)
        .where(
            Instrument.ticker.in_(candidates),
            PriceBar.close.is_not(None),
            ~inconsistent_yahoo_price(),
            (PriceBar.date < expected_session.date) | (PriceBar.fetched_at >= required_quote_fetch(expected_session)),
        )
        .group_by(Instrument.ticker)
    ).all()
    dates_by_ticker = {str(ticker): latest_date for ticker, latest_date in rows if latest_date is not None}
    used_ticker = next((ticker for ticker in candidates if ticker in dates_by_ticker), None)
    latest_date = dates_by_ticker.get(used_ticker or "")
    candidate_dates = {
        ticker: value.isoformat()
        for ticker, value in dates_by_ticker.items()
    }
    detail = (
        f"Trend-Ampel nutzt {used_ticker or MARKET_TREND_BENCHMARK}. "
        f"Fallback-Reihen: {', '.join(candidates[1:]) or 'keine'}."
    )
    return _session_date_freshness(
        now,
        "trend_benchmark",
        latest_date,
        expected_session=expected_session,
        detail=detail,
        metadata={
            "benchmark": MARKET_TREND_BENCHMARK,
            "used_ticker": used_ticker,
            "candidate_dates": candidate_dates,
        },
    )


def _tracked_fundamentals_freshness(db, now: datetime) -> ServiceFreshness:
    tracked = _tracked_fundamental_tickers(db)
    profiles = db.scalars(select(Instrument).where(Instrument.ticker.in_(tracked))).all() if tracked else []
    excluded = set()
    for profile in profiles:
        metadata = profile.metadata_json or {}
        listing = metadata.get("nasdaq_listing") or {}
        kind = classify_instrument(
            ticker=profile.ticker, name=profile.name or "", asset_class=profile.asset_class or "",
            etf=str(listing.get("etf", "")), nextshares=str(listing.get("nextshares", "")),
            sec_sic=metadata.get("sec_sic") or "", sec_forms=metadata.get("sec_forms"),
            previous_type=metadata.get("instrument_type", ""),
        )
        if kind == "etf":
            excluded.add(profile.ticker.upper())
    # Include curated fallback classifications even if an instrument profile is missing.
    excluded.update(ticker for ticker in tracked if classify_instrument(ticker=ticker) == "etf")
    tickers = [ticker for ticker in tracked if ticker not in excluded]
    if not tickers:
        return ServiceFreshness(
            name="fundamentals_tracked", status="fresh", as_of="", lag_minutes=0,
            detail="Keine getrackten Aktien mit erforderlichem Fundamentaldatencheck; ETFs sind ausgeschlossen.",
            metadata={"tracked_tickers": [], "missing_tickers": [], "excluded_etf_tickers": sorted(excluded), "not_applicable": True},
        )

    rows = db.execute(
        select(FundamentalSnapshot.ticker, func.max(FundamentalSnapshot.as_of))
        .where(FundamentalSnapshot.ticker.in_(tickers), FundamentalSnapshot.fiscal_period != "")
        .group_by(FundamentalSnapshot.ticker)
    ).all()
    latest_by_ticker = {
        str(ticker).upper(): latest_date
        for ticker, latest_date in rows
        if ticker and latest_date is not None
    }
    missing_tickers = [ticker for ticker in tickers if ticker not in latest_by_ticker]
    if not latest_by_ticker:
        return _missing(
            "fundamentals_tracked",
            detail="Für offene Positionen, Watchlist oder zuletzt geöffnete Aktien fehlen Fundamental-Snapshots.",
            metadata={"tracked_tickers": tickers, "missing_tickers": missing_tickers, "excluded_etf_tickers": sorted(excluded)},
        )

    oldest_fresh_ticker = min(latest_by_ticker, key=lambda ticker: latest_by_ticker[ticker])
    latest_date = latest_by_ticker[oldest_fresh_ticker]
    stale_tickers = [ticker for ticker, day in latest_by_ticker.items()
                     if _date_lag_minutes(now, day) > MAX_TRACKED_FUNDAMENTAL_LAG_DAYS * 24 * 60]
    current_count = len(latest_by_ticker) - len(stale_tickers)
    base = _date_freshness(
        now,
        "fundamentals_tracked",
        latest_date,
        max_lag_days=MAX_TRACKED_FUNDAMENTAL_LAG_DAYS,
        detail=(
            f"{current_count} von {len(tickers)} Aktien im persönlichen Prüfumfang sind aktuell. "
            "Er umfasst offene Positionen, die Watchlist und zuletzt geöffnete Aktien."
            + (f" Ältester Stand: {oldest_fresh_ticker} ({latest_date:%d.%m.%Y})." if stale_tickers else "")
            + (f" Ohne bestätigte Berichtsperiode: {', '.join(missing_tickers)}." if missing_tickers else "")
        ),
        metadata={
            "tracked_tickers": tickers,
            "excluded_etf_tickers": sorted(excluded),
            "missing_tickers": missing_tickers,
            "stale_tickers": sorted(stale_tickers),
            "current_count": current_count,
            "ticker_dates": {
                ticker: value.isoformat()
                for ticker, value in latest_by_ticker.items()
            },
        },
    )
    if missing_tickers and base.status == "fresh":
        return base.model_copy(update={"status": "stale"})
    return base


def _tracked_fundamental_tickers(db) -> list[str]:
    tickers: list[str] = []
    rows = db.scalars(select(Position.ticker).where(Position.is_open.is_(True))).all()
    tickers.extend(str(ticker) for ticker in rows if ticker)

    workspace = db.get(AppSetting, "workspace")
    if workspace is not None and isinstance(workspace.value_json, dict):
        values = workspace.value_json
        tickers.extend(_list_values(values.get("watchlist")))
        tickers.extend(_list_values(values.get("recent_tickers")))

    return _dedupe_tickers(tickers)[:100]


def _list_values(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item]


def _dedupe_tickers(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        clean = str(value or "").strip().upper()
        if clean and clean not in out:
            out.append(clean)
    return out


def _missing(service_name: str, *, detail: str = "", metadata: dict | None = None) -> ServiceFreshness:
    return ServiceFreshness(name=service_name, status="missing", as_of="", lag_minutes=0, detail=detail, metadata=metadata or {})


def _session_metadata(session: ExpectedMarketSession) -> dict:
    return {
        "expected_as_of": session.date.isoformat(),
        "session_phase": session.phase,
        "session_open_at": session.open_at.isoformat() if session.open_at else None,
        "session_close_at": session.close_at.isoformat() if session.close_at else None,
    }


def _date_lag_minutes(now: datetime, value: date | None) -> int:
    if value is None:
        return 0
    return _lag_minutes(now, datetime.combine(value, time.min, tzinfo=UTC))


def _lag_minutes(now: datetime, then: datetime) -> int:
    return max(0, int((now - then).total_seconds() // 60))


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
