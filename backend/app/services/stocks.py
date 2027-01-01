from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Instrument
from app.db.session import SessionLocal
from app.domain.stocks.assessment import StockAssessmentResult, compute_stock_assessment
from app.domain.stocks.instrument_type import classify_instrument
from app.repositories import fundamentals as fundamentals_repository
from app.repositories import market as market_repository
from app.repositories import earnings as earnings_repository
from app.repositories import prices as price_repository
from app.repositories import relative_strength as rs_repository
from app.repositories import sec13f as sec13f_repository
from app.repositories import stock_assessments as stock_assessment_repository
from app.repositories.fundamentals import (
    FundamentalSnapshotRow,
    FundamentalSnapshotWrite,
    FundamentalsRepositoryUnavailable,
)
from app.repositories.market import MarketRepositoryUnavailable
from app.repositories.prices import PriceRepositoryUnavailable
from app.repositories.relative_strength import RelativeStrengthRepositoryUnavailable, RsRatingRow
from app.repositories.sec13f import Institutional13FTrendRow, Sec13FRepositoryUnavailable
from app.repositories.stock_assessments import (
    StockAssessmentRepositoryUnavailable,
)
from app.services.relative_strength import configured_rs_source, get_stock_rs_rating, rating_metadata, validated_local_rating
from app.services.assessment_quality import dependency_quality
from app.services.market_calendar import completed_us_market_session, price_is_current
from app.services.settings import get_app_settings
from app.schemas import (
    StockEarningsWarning,
    StockAssessmentCheck,
    StockAssessmentCompareItem,
    StockAssessmentCompareResponse,
    StockAssessmentMetrics,
    StockAssessmentRankingItem,
    StockAssessmentRankingResponse,
    StockAssessmentResponse,
    StockAssessmentScores,
    StockAssessmentSignal,
    StockAssessmentSignalState,
    StockFundamentalsItem,
    StockFundamentalsResponse,
    StockFundamentalsUpdateRequest,
    StockSearchItem,
    StockSearchResponse,
    StockSignalChange,
    StockSignalChangesResponse,
)


def search_stocks(query: str, *, limit: int = 8) -> StockSearchResponse:
    clean = " ".join(query.strip().split())
    if not clean:
        return StockSearchResponse(query="", rows=[])
    pattern = f"%{clean}%"
    try:
        with SessionLocal() as db:
            rows = list(
                db.scalars(
                    select(Instrument)
                    .where(or_(Instrument.ticker.ilike(pattern), Instrument.name.ilike(pattern)))
                    .order_by(
                        (Instrument.ticker.ilike(f"{clean}%")).desc(),
                        Instrument.ticker.asc(),
                    )
                    .limit(max(1, min(limit, 20)))
                ).all()
            )
    except SQLAlchemyError:
        rows = []
    return StockSearchResponse(
        query=clean,
        rows=[
            StockSearchItem(
                ticker=row.ticker,
                name=row.name or row.ticker,
                yahoo_symbol=row.yahoo_symbol or "",
                exchange=row.exchange or "",
            )
            for row in rows
        ],
    )


def get_stock_signal_changes(ticker: str) -> StockSignalChangesResponse:
    clean = ticker.strip().upper()
    try:
        bars = price_repository.list_price_bars(clean)
    except PriceRepositoryUnavailable:
        bars = []
    if len(bars) < 51:
        return StockSignalChangesResponse(ticker=clean, current_as_of="", changes=[])
    try:
        rs_row = get_stock_rs_rating(clean)
    except RelativeStrengthRepositoryUnavailable:
        rs_row = None
    fundamentals = _fundamentals_context(_safe_latest_fundamentals(clean))
    institutional = _institutional_context(_safe_latest_13f(clean))
    current = compute_stock_assessment(
        clean,
        bars,
        rs_context=_rs_context(rs_row),
        fundamentals_context=fundamentals,
        institutional_context=institutional,
        score_weights=_assessment_score_weights(),
    )
    previous = compute_stock_assessment(
        clean,
        bars[:-1],
        rs_context=_rs_context(rs_row),
        fundamentals_context=fundamentals,
        institutional_context=institutional,
        score_weights=_assessment_score_weights(),
    )
    changes = _assessment_changes(current, previous)
    return StockSignalChangesResponse(
        ticker=clean,
        current_as_of=current.as_of,
        previous_as_of=previous.as_of,
        changes=changes,
    )


def _assessment_changes(
    current: StockAssessmentResult,
    previous: StockAssessmentResult,
) -> list[StockSignalChange]:
    changes: list[StockSignalChange] = []
    previous_checks = {check.label: check for check in previous.checks}
    for check in current.checks:
        old = previous_checks.get(check.label)
        if old is None or old.passed == check.passed:
            continue
        changes.append(
            StockSignalChange(
                kind="resolved" if check.passed else "new",
                source="rule",
                effect="improvement" if check.passed else "deterioration",
                category=check.category,
                label=check.label,
                detail=_signal_transition_detail(old.detail, check.detail),
            )
        )
    current_signals = {(signal.category, signal.label): signal for signal in current.chart_signals}
    previous_signals = {(signal.category, signal.label): signal for signal in previous.chart_signals}
    for key, signal in current_signals.items():
        if key not in previous_signals:
            state = current.chart_signal_states.get(signal.label)
            changes.append(StockSignalChange(
                kind="new",
                source="chart_signal",
                effect={"positive": "improvement", "negative": "deterioration"}.get(
                    signal.category, "neutral"
                ),
                category=signal.category,
                label=signal.label,
                detail=state.detail if state is not None else signal.detail,
            ))
    for key, signal in previous_signals.items():
        if key not in current_signals:
            state = current.chart_signal_states.get(signal.label)
            if state is not None and (not state.available or state.active):
                continue
            changes.append(StockSignalChange(
                kind="resolved",
                source="chart_signal",
                effect={"positive": "deterioration", "negative": "improvement"}.get(
                    signal.category, "neutral"
                ),
                category=signal.category,
                label=signal.label,
                detail=_signal_transition_detail(
                    signal.detail,
                    state.detail if state is not None else "Auslöseschwelle aktuell nicht mehr erfüllt.",
                ),
            ))
    return changes[:20]


def _signal_transition_detail(previous: str, current: str) -> str:
    old = previous.strip()
    new = current.strip()
    if old and new and old != new:
        return f"Vorher: {old} · Aktuell: {new}"
    if new:
        return f"Aktuell: {new}"
    if old:
        return f"Vorher: {old} · Aktuelle Auslöseschwelle nicht mehr erfüllt."
    return "Aktuelle Auslöseschwelle nicht mehr erfüllt."

def get_stock_assessment(ticker: str) -> StockAssessmentResponse:
    clean = ticker.strip().upper()
    try:
        bars = price_repository.list_price_bars(clean)
    except PriceRepositoryUnavailable:
        bars = []

    try:
        rs_row = get_stock_rs_rating(clean)
    except RelativeStrengthRepositoryUnavailable:
        rs_row = None

    fundamentals_row = _safe_latest_fundamentals(clean)
    institutional_row = _safe_latest_13f(clean)
    fundamentals_context = _fundamentals_context(fundamentals_row)
    profile = fundamentals_repository.get_instrument_profile(clean)
    if profile:
        meta = profile.get("metadata") or {}
        fundamentals_context["instrument_type"] = classify_instrument(
            ticker=clean, name=profile.get("name", ""), asset_class=profile.get("asset_class", ""),
            etf=str((meta.get("nasdaq_listing") or {}).get("etf", "")),
            nextshares=str((meta.get("nasdaq_listing") or {}).get("nextshares", "")),
            sec_sic=meta.get("sec_sic") or "",
            sec_forms=meta.get("sec_forms"), previous_type=meta.get("instrument_type", ""))
    institutional_context = _institutional_context(institutional_row)
    rs_context = _rs_context(rs_row)
    result = compute_stock_assessment(
        clean,
        bars,
        rs_context=rs_context,
        fundamentals_context=fundamentals_context,
        institutional_context=institutional_context,
        score_weights=_assessment_score_weights(),
    )
    response = _to_response(result)
    from app.services.assessment_version import calculation_identity
    response.calculation = calculation_identity(_assessment_score_weights())
    response.data_quality = dependency_quality(
        fundamentals_context, institutional_context, rs_context,
    )
    latest = bars[-1] if bars else None
    response.data_quality["prices"] = {
        "status": "fresh" if latest and price_is_current(latest.date, getattr(latest, "fetched_at", None)) else "stale" if latest else "missing",
        "as_of": latest.date.isoformat() if latest else None,
        "fetched_at": getattr(latest, "fetched_at", None).isoformat() if latest and getattr(latest, "fetched_at", None) else None,
        "label": "Kursabruf",
    }
    if response.source != "missing" and any(item["status"] != "fresh" for item in response.data_quality.values()):
        response.data_status = "stale"
    return response


def get_stock_assessment_compare(*, tickers: str, limit: int = 12) -> StockAssessmentCompareResponse:
    requested = _parse_compare_tickers(tickers, limit=limit)
    if len(requested) < 2:
        raise ValueError("Bitte mindestens zwei Ticker für den Aktienvergleich angeben.")

    items: list[StockAssessmentCompareItem] = []
    for result, rs_row, rs_context in _build_assessment_results(requested):
        items.append(
            _to_compare_item(
                result,
                name=rs_row.name if rs_row else result.ticker,
                rs_context=rs_context,
            )
        )

    items.sort(
        key=lambda item: (
            item.overall_status == "available",
            item.overall_score,
            item.technical_score,
            item.rs_rating or 0,
            item.ticker,
        ),
        reverse=True,
    )
    ranked = [item.model_copy(update={"rank": index + 1}) for index, item in enumerate(items)]
    missing = [item.ticker for item in ranked if item.source == "missing"]
    database_count = len(ranked) - len(missing)
    source = "database" if database_count == len(ranked) else "partial" if database_count > 0 else "missing"
    as_of = ranked[0].as_of if ranked else date.today().isoformat()
    return StockAssessmentCompareResponse(
        as_of=as_of,
        source=source,
        requested_tickers=requested,
        missing_tickers=missing,
        rows=ranked,
    )


def get_stock_assessment_ranking(*, limit: int = 50) -> StockAssessmentRankingResponse:
    clean_limit = max(1, min(500, limit))
    try:
        snapshot_rows = stock_assessment_repository.list_snapshots(limit=clean_limit)
        total_count = stock_assessment_repository.count_snapshots()
    except StockAssessmentRepositoryUnavailable:
        snapshot_rows = []
        total_count = 0
    if not snapshot_rows:
        return StockAssessmentRankingResponse(
            as_of=date.today().isoformat(),
            source="missing",
            total_count=0,
            limit=clean_limit,
            rows=[],
        )
    rows = [StockAssessmentRankingItem.model_validate(row.item_json) for row in snapshot_rows]
    return StockAssessmentRankingResponse(
        as_of=max(row.as_of for row in snapshot_rows).isoformat(),
        source="database",
        total_count=total_count,
        limit=clean_limit,
        rows=rows,
    )


def refresh_stock_assessment_snapshots(
    *,
    limit: int = 120,
    source_job_id: str = "",
) -> dict[str, Any]:
    from app.services.stock_screening import screen_universe

    # Keep the legacy argument for callers; it no longer restricts candidates by RS rank.
    return screen_universe(source_job_id=source_job_id)


def _compute_stock_assessment_ranking(*, limit: int = 120) -> StockAssessmentRankingResponse:
    clean_limit = max(1, min(500, limit))
    try:
        source = configured_rs_source()
        total_count, rs_rows = rs_repository.ranked_rs_ratings(
            source=source, limit=clean_limit, session_date=completed_us_market_session().date,
        )
    except RelativeStrengthRepositoryUnavailable:
        total_count = 0
        rs_rows = []
    if not rs_rows:
        return StockAssessmentRankingResponse(
            as_of=date.today().isoformat(),
            source="missing",
            total_count=total_count,
            limit=clean_limit,
            rows=[],
        )

    rows: list[StockAssessmentRankingItem] = []
    assessment_rows = _build_assessment_results(
        [row.ticker for row in rs_rows],
        primary_rs_rows={row.ticker: row for row in rs_rows},
    )
    for result, rs_row, _rs_context_data in assessment_rows:
        if result.source != "database":
            continue
        rows.append(_to_ranking_item(result, rs_row.name if rs_row else result.ticker))

    rows.sort(key=lambda item: (item.overall_score, item.technical_score, item.rs_rating or 0), reverse=True)
    return StockAssessmentRankingResponse(
        as_of=rows[0].as_of if rows else rs_rows[0].date.isoformat(),
        source="database" if rows else "missing",
        total_count=total_count,
        limit=clean_limit,
        rows=rows,
    )


def get_stock_fundamentals(ticker: str) -> StockFundamentalsResponse:
    clean = ticker.strip().upper()
    row = _safe_latest_fundamentals(clean)
    if row is None:
        return StockFundamentalsResponse(ticker=clean, source="missing", item=None)
    return StockFundamentalsResponse(ticker=clean, source="database", item=_fundamental_item(row))


def update_stock_fundamentals(
    ticker: str,
    request: StockFundamentalsUpdateRequest,
) -> StockFundamentalsResponse:
    clean = ticker.strip().upper()
    as_of = _parse_iso_date(request.as_of) or date.today()
    next_earnings = _parse_iso_date(request.next_earnings_date)
    eps_quarter_history = _coerce_eps_quarter_history(request.eps_quarter_history)
    annual_eps_history = _coerce_annual_eps_history(request.annual_eps_history)
    revenue_quarter_history = _coerce_revenue_quarter_history(request.revenue_quarter_history)
    annual_revenue_history = _coerce_annual_revenue_history(request.annual_revenue_history)
    latest_eps_growth = _latest_eps_growth(eps_quarter_history)
    latest_annual_eps_growth = _latest_annual_eps_growth(annual_eps_history)
    latest_revenue_growth = _latest_revenue_growth(revenue_quarter_history)
    latest_annual_revenue_growth = _latest_annual_revenue_growth(annual_revenue_history)
    row = fundamentals_repository.upsert_fundamentals(
        FundamentalSnapshotWrite(
            ticker=clean,
            as_of=as_of,
            source=request.source.strip() or "manual",
            fiscal_period=request.fiscal_period.strip(),
            quarterly_eps_growth_pct=(
                latest_eps_growth
                if latest_eps_growth is not None
                else request.quarterly_eps_growth_pct
            ),
            annual_eps_growth_pct=(
                latest_annual_eps_growth
                if latest_annual_eps_growth is not None
                else request.annual_eps_growth_pct
            ),
            quarterly_revenue_growth_pct=(
                latest_revenue_growth
                if latest_revenue_growth is not None
                else request.quarterly_revenue_growth_pct
            ),
            annual_revenue_growth_pct=(
                latest_annual_revenue_growth
                if latest_annual_revenue_growth is not None
                else request.annual_revenue_growth_pct
            ),
            roe_pct=request.roe_pct,
            profit_margin_pct=request.profit_margin_pct,
            trailing_eps=request.trailing_eps,
            quarterly_eps_accelerating=request.quarterly_eps_accelerating,
            quarterly_revenue_accelerating=request.quarterly_revenue_accelerating,
            institutional_holders=None,
            institutional_ownership_pct=None,
            next_earnings_date=next_earnings,
            beta=request.beta,
            metadata_json={
                "entered_via": "web",
                "eps_quarter_history": eps_quarter_history,
                "annual_eps_history": annual_eps_history,
                "revenue_quarter_history": revenue_quarter_history,
                "annual_revenue_history": annual_revenue_history,
            },
        )
    )
    return StockFundamentalsResponse(ticker=clean, source="database", item=_fundamental_item(row))


def _rs_context(
    row: RsRatingRow | None,
    *,
    computed_row: RsRatingRow | None = None,
    load_computed: bool = True,
) -> dict:
    if row is None:
        return {}
    if row.source != "computed" and computed_row is None and load_computed:
        try:
            computed_row = validated_local_rating(
                rs_repository.get_latest_rs_rating(row.ticker, source="computed", snapshot_only=True),
                min_date=completed_us_market_session().date,
            )
        except RelativeStrengthRepositoryUnavailable:
            computed_row = None
    metadata = rating_metadata(row, computed_row)
    return {
        "rating": row.rating,
        "as_of": row.date.isoformat(),
        "percentile": row.percentile,
        "score": row.score,
        "method": row.method,
        "source": row.source,
        "universe_size": row.universe_size,
        "ret_1m_pct": metadata.get("ret_1m_pct"),
        "ret_3m_pct": metadata.get("ret_3m_pct"),
        "ret_6m_pct": metadata.get("ret_6m_pct"),
        "ret_12m_pct": metadata.get("ret_12m_pct"),
        "excess_return_3m_pct": metadata.get("excess_return_3m_pct"),
        "excess_return_6m_pct": metadata.get("excess_return_6m_pct"),
        "excess_return_12m_pct": metadata.get("excess_return_12m_pct"),
        "rs_line_last": metadata.get("rs_line_last"),
        "line_as_of": metadata.get("rs_line_data_as_of") or (
            (computed_row.date if computed_row is not None else row.date).isoformat()
            if row.source == "computed" or computed_row is not None else None
        ),
        "ema21": metadata.get("rs_ema21_last"),
        "sma50": metadata.get("rs_sma50_last") if metadata.get("rs_sma50_last") is not None else metadata.get("rs_ema50_last"),
        "above_21": metadata.get("above_21"),
        "above_50": metadata.get("above_50"),
        "above_200": metadata.get("above_200"),
        "trend_5w": metadata.get("trend_5w"),
        "trend_13w": metadata.get("trend_13w"),
        "distance_to_high_pct": metadata.get("distance_to_high_pct"),
        "near_high_52w": metadata.get("near_high_52w"),
        "new_high_52w": metadata.get("new_high_52w"),
        "rs_history": metadata.get("rs_history") if isinstance(metadata.get("rs_history"), list) else [],
        "rs_3m_percentile": metadata.get("rs_3m_percentile"),
        "rs_6m_percentile": metadata.get("rs_6m_percentile"),
        "rs_12m_percentile": metadata.get("rs_12m_percentile"),
        "rs_3m_rating": metadata.get("rs_3m_rating"),
        "rs_6m_rating": metadata.get("rs_6m_rating"),
        "rs_12m_rating": metadata.get("rs_12m_rating"),
    }


def _safe_latest_fundamentals(ticker: str) -> FundamentalSnapshotRow | None:
    try:
        return fundamentals_repository.get_latest_fundamentals(ticker)
    except FundamentalsRepositoryUnavailable:
        return None


def _safe_latest_13f(ticker: str) -> Institutional13FTrendRow | None:
    try:
        return sec13f_repository.get_latest_trend_for_ticker(ticker)
    except Sec13FRepositoryUnavailable:
        return None


def _build_assessment_result(ticker: str) -> tuple[StockAssessmentResult, RsRatingRow | None, dict]:
    clean = ticker.strip().upper()
    try:
        bars = price_repository.list_price_bars(clean)
    except PriceRepositoryUnavailable:
        bars = []

    try:
        rs_row = get_stock_rs_rating(clean)
    except RelativeStrengthRepositoryUnavailable:
        rs_row = None

    rs_context = _rs_context(rs_row)
    result = compute_stock_assessment(
        clean,
        bars,
        rs_context=rs_context,
        fundamentals_context=_fundamentals_context(_safe_latest_fundamentals(clean)),
        institutional_context=_institutional_context(_safe_latest_13f(clean)),
        score_weights=_assessment_score_weights(),
    )
    return result, rs_row, rs_context


def _build_assessment_results(
    tickers: list[str],
    *,
    primary_rs_rows: dict[str, RsRatingRow] | None = None,
) -> list[tuple[StockAssessmentResult, RsRatingRow | None, dict]]:
    return [
        (compute_stock_assessment(ticker, **inputs), row, inputs["rs_context"])
        for ticker, row, inputs in _load_assessment_inputs(tickers, primary_rs_rows=primary_rs_rows)
    ]


def _load_assessment_inputs(
    tickers: list[str],
    *,
    primary_rs_rows: dict[str, RsRatingRow] | None = None,
    strict: bool = False,
) -> list[tuple[str, RsRatingRow | None, dict]]:
    clean_tickers = list(dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip()))
    if not clean_tickers:
        return []

    try:
        bars_by_ticker = market_repository.load_cached_ohlcv_for_tickers(
            clean_tickers,
            start_date=date(1900, 1, 1),
        )
    except MarketRepositoryUnavailable:
        if strict:
            raise
        bars_by_ticker = {}
    try:
        fundamentals_by_ticker = fundamentals_repository.get_latest_fundamentals_for_tickers(clean_tickers)
    except FundamentalsRepositoryUnavailable:
        if strict:
            raise
        fundamentals_by_ticker = {}
    try:
        instrument_profiles = fundamentals_repository.get_instrument_profiles_for_tickers(clean_tickers)
    except SQLAlchemyError:
        instrument_profiles = {}
    try:
        institutional_by_ticker = sec13f_repository.get_latest_trends_for_tickers(clean_tickers)
    except Sec13FRepositoryUnavailable:
        if strict:
            raise
        institutional_by_ticker = {}

    selected_source = configured_rs_source()
    if primary_rs_rows is None:
        try:
            primary_rs_rows = rs_repository.get_latest_rs_ratings_for_tickers(
                clean_tickers,
                source=selected_source,
                snapshot_only=True,
            )
        except RelativeStrengthRepositoryUnavailable:
            if strict:
                raise
            primary_rs_rows = {}
    try:
        computed_rs_rows = (
            primary_rs_rows
            if selected_source == "computed"
            else rs_repository.get_latest_rs_ratings_for_tickers(clean_tickers, source="computed", snapshot_only=True)
        )
    except RelativeStrengthRepositoryUnavailable:
        if strict:
            raise
        computed_rs_rows = {}

    results = []
    score_weights = _assessment_score_weights()
    min_local_date = completed_us_market_session().date
    try:
        earnings_dates = earnings_repository.next_earnings_dates([
            ticker for ticker, row in fundamentals_by_ticker.items()
            if row.next_earnings_date is None or row.next_earnings_date < date.today()
        ])
    except earnings_repository.EarningsRepositoryUnavailable:
        if strict:
            raise
        earnings_dates = {}
    for ticker in clean_tickers:
        computed_row = validated_local_rating(computed_rs_rows.get(ticker), min_date=min_local_date)
        csv_row = primary_rs_rows.get(ticker) if selected_source == "csv_latest" else None
        rs_row = csv_row if csv_row and csv_row.source == "csv_latest" and csv_row.rating is not None else computed_row
        rs_context = _rs_context(
            rs_row,
            computed_row=computed_row,
            load_computed=False,
        )
        if not rs_context and computed_rs_rows.get(ticker):
            rejected = computed_rs_rows[ticker]
            rs_context = {"source": "computed", "as_of": (rejected.metadata_json or {}).get("fred_price_as_of"),
                          "rating_date": rejected.date.isoformat(), "invalid_rating": True}
        context = _fundamentals_context(
            fundamentals_by_ticker.get(ticker), load_earnings=False, next_earnings=earnings_dates.get(ticker),
        )
        profile = instrument_profiles.get(ticker) or {}
        if profile:
            meta = profile.get("metadata") or {}
            context["instrument_type"] = classify_instrument(
                ticker=ticker, name=profile.get("name", ""), asset_class=profile.get("asset_class", ""),
                etf=str((meta.get("nasdaq_listing") or {}).get("etf", "")),
                nextshares=str((meta.get("nasdaq_listing") or {}).get("nextshares", "")),
                sec_sic=meta.get("sec_sic") or "",
                sec_forms=meta.get("sec_forms"), previous_type=meta.get("instrument_type", ""))
        results.append((ticker, rs_row, {
            "bars": bars_by_ticker.get(ticker, []),
            "rs_context": rs_context,
            "fundamentals_context": context,
            "institutional_context": _institutional_context(institutional_by_ticker.get(ticker)),
            "score_weights": score_weights,
        }))
    return results


def _assessment_score_weights() -> dict[str, dict[str, float]]:
    return get_app_settings().assessment_score_weights.model_dump()


def _fundamentals_context(
    row: FundamentalSnapshotRow | None, *, load_earnings: bool = True, next_earnings: date | None = None,
) -> dict:
    if row is None:
        return {}
    eps_quarter_history = _eps_history_from_metadata(row.metadata_json)
    annual_eps_history = _annual_eps_history_from_metadata(row.metadata_json)
    revenue_quarter_history = _revenue_quarter_history_from_metadata(row.metadata_json)
    annual_revenue_history = _annual_revenue_history_from_metadata(row.metadata_json)
    if not annual_eps_history:
        annual_eps_history = _single_annual_eps_history(row.annual_eps_growth_pct, row.as_of)
    if not annual_revenue_history:
        annual_revenue_history = _single_annual_revenue_history(row.annual_revenue_growth_pct, row.as_of)
    roe_history = _roe_history_from_metadata(row.metadata_json)
    if load_earnings:
        next_earnings = _next_earnings_date(row)
    elif row.next_earnings_date is not None and row.next_earnings_date >= date.today():
        next_earnings = row.next_earnings_date
    return {
        "ticker": row.ticker,
        "as_of": row.as_of.isoformat(),
        "source": row.source,
        "fiscal_period": row.fiscal_period,
        "report_refresh": row.metadata_json.get("report_refresh"),
        "instrument_type": row.metadata_json.get("instrument_type", "unknown"),
        "quarterly_eps_growth_pct": row.quarterly_eps_growth_pct,
        "annual_eps_growth_pct": row.annual_eps_growth_pct,
        "quarterly_revenue_growth_pct": row.quarterly_revenue_growth_pct,
        "annual_revenue_growth_pct": row.annual_revenue_growth_pct,
        "roe_pct": row.roe_pct,
        "profit_margin_pct": row.profit_margin_pct,
        "trailing_eps": row.trailing_eps,
        "quarterly_eps_accelerating": row.quarterly_eps_accelerating,
        "quarterly_revenue_accelerating": row.quarterly_revenue_accelerating,
        "next_earnings_date": next_earnings.isoformat() if next_earnings else None,
        "beta": row.beta,
        "eps_quarter_history": eps_quarter_history,
        "annual_eps_history": annual_eps_history,
        "revenue_quarter_history": revenue_quarter_history,
        "annual_revenue_history": annual_revenue_history,
        "roe_history": roe_history,
    }


def _institutional_context(row: Institutional13FTrendRow | None) -> dict:
    if row is None:
        return {}
    raw = row.raw_json or {}
    return {
        "ticker": row.ticker,
        "report_period": raw.get("period") or row.report_period.isoformat(),
        "holder_count": raw.get("holder_count") or row.holders_count,
        "holder_count_delta": raw.get("holder_count_delta"),
        "large_holder_count": raw.get("large_holder_count"),
        "large_holder_delta": raw.get("large_holder_delta"),
        "trend": raw.get("trend"),
    }


def _fundamental_item(row: FundamentalSnapshotRow) -> StockFundamentalsItem:
    eps_quarter_history = _eps_history_from_metadata(row.metadata_json)
    annual_eps_history = _annual_eps_history_from_metadata(row.metadata_json)
    revenue_quarter_history = _revenue_quarter_history_from_metadata(row.metadata_json)
    annual_revenue_history = _annual_revenue_history_from_metadata(row.metadata_json)
    if not annual_eps_history:
        annual_eps_history = _single_annual_eps_history(row.annual_eps_growth_pct, row.as_of)
    if not annual_revenue_history:
        annual_revenue_history = _single_annual_revenue_history(row.annual_revenue_growth_pct, row.as_of)
    roe_history = _roe_history_from_metadata(row.metadata_json)
    next_earnings = _next_earnings_date(row)
    return StockFundamentalsItem(
        ticker=row.ticker,
        as_of=row.as_of.isoformat(),
        source=row.source,
        fiscal_period=row.fiscal_period,
        quarterly_eps_growth_pct=row.quarterly_eps_growth_pct,
        annual_eps_growth_pct=row.annual_eps_growth_pct,
        quarterly_revenue_growth_pct=row.quarterly_revenue_growth_pct,
        annual_revenue_growth_pct=row.annual_revenue_growth_pct,
        roe_pct=row.roe_pct,
        profit_margin_pct=row.profit_margin_pct,
        trailing_eps=row.trailing_eps,
        quarterly_eps_accelerating=row.quarterly_eps_accelerating,
        quarterly_revenue_accelerating=row.quarterly_revenue_accelerating,
        next_earnings_date=next_earnings.isoformat() if next_earnings else None,
        beta=row.beta,
        eps_quarter_history=eps_quarter_history,
        annual_eps_history=annual_eps_history,
        revenue_quarter_history=revenue_quarter_history,
        annual_revenue_history=annual_revenue_history,
        roe_history=roe_history,
    )


def _next_earnings_date(row: FundamentalSnapshotRow) -> date | None:
    try:
        calendar_event = earnings_repository.next_earnings_event(row.ticker, include_fmp=False)
        if calendar_event is not None:
            return calendar_event[0]
    except earnings_repository.EarningsRepositoryUnavailable:
        pass
    if row.next_earnings_date and row.next_earnings_date >= date.today():
        return row.next_earnings_date
    try:
        return earnings_repository.next_earnings_date(row.ticker)
    except earnings_repository.EarningsRepositoryUnavailable:
        return None


def _eps_history_from_metadata(metadata: dict | None) -> list[dict[str, Any]]:
    raw = dict(metadata or {})
    candidates = [
        raw.get("eps_quarter_history"),
        (raw.get("enrichment") or {}).get("eps_quarter_history") if isinstance(raw.get("enrichment"), dict) else None,
        (raw.get("enrichment") or {}).get("eps_growth") if isinstance(raw.get("enrichment"), dict) else None,
        raw.get("eps_growth"),
    ]
    for candidate in candidates:
        history = _coerce_eps_quarter_history(candidate)
        if history:
            return history
    return []


def _annual_eps_history_from_metadata(metadata: dict | None) -> list[dict[str, Any]]:
    raw = dict(metadata or {})
    candidates = [
        raw.get("annual_eps_history"),
        (raw.get("enrichment") or {}).get("annual_eps_history") if isinstance(raw.get("enrichment"), dict) else None,
        (raw.get("enrichment") or {}).get("annual_eps_growth") if isinstance(raw.get("enrichment"), dict) else None,
        raw.get("annual_eps_growth"),
    ]
    for candidate in candidates:
        history = _coerce_annual_eps_history(candidate)
        if history:
            return history
    return []


def _revenue_quarter_history_from_metadata(metadata: dict | None) -> list[dict[str, Any]]:
    raw = dict(metadata or {})
    candidates = [
        raw.get("revenue_quarter_history"),
        (raw.get("enrichment") or {}).get("revenue_quarter_history") if isinstance(raw.get("enrichment"), dict) else None,
        (raw.get("enrichment") or {}).get("revenue_growth") if isinstance(raw.get("enrichment"), dict) else None,
        raw.get("revenue_growth"),
    ]
    for candidate in candidates:
        history = _coerce_revenue_quarter_history(candidate)
        if history:
            return history
    return []


def _annual_revenue_history_from_metadata(metadata: dict | None) -> list[dict[str, Any]]:
    raw = dict(metadata or {})
    candidates = [
        raw.get("annual_revenue_history"),
        (raw.get("enrichment") or {}).get("annual_revenue_history") if isinstance(raw.get("enrichment"), dict) else None,
        (raw.get("enrichment") or {}).get("annual_revenue_growth") if isinstance(raw.get("enrichment"), dict) else None,
        raw.get("annual_revenue_growth"),
    ]
    for candidate in candidates:
        history = _coerce_annual_revenue_history(candidate)
        if history:
            return history
    return []


def _roe_history_from_metadata(metadata: dict | None) -> list[dict[str, Any]]:
    raw = dict(metadata or {})
    candidates = [
        raw.get("roe_history"),
        (raw.get("enrichment") or {}).get("roe_history") if isinstance(raw.get("enrichment"), dict) else None,
        (raw.get("enrichment") or {}).get("annual_roe") if isinstance(raw.get("enrichment"), dict) else None,
        raw.get("annual_roe"),
    ]
    for candidate in candidates:
        history = _coerce_roe_history(candidate)
        if history:
            return history
    return []


def _coerce_eps_quarter_history(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    entries = value
    if not isinstance(entries, list):
        return []
    out: list[dict[str, Any]] = []
    for item in entries:
        if hasattr(item, "model_dump"):
            raw = item.model_dump()
        elif isinstance(item, dict):
            raw = item
        else:
            continue
        fiscal_period = str(raw.get("fiscal_period") or raw.get("label") or raw.get("period") or "").strip()
        current = _first_float(raw, "eps_current_quarter", "current", "eps", "epsDiluted", "epsdiluted")
        previous = _first_float(raw, "eps_same_quarter_last_year", "previous", "prior", "prior_eps")
        growth = _computed_eps_growth(current, previous)
        if growth is None and current is None and previous is None:
            growth = _first_float(raw, "eps_growth_yoy_pct", "growth_pct", "quarterly_eps_growth_pct", "yoy_growth_pct")
        out.append(
            {
                "fiscal_period": fiscal_period,
                "fiscal_year": str(raw.get("fiscal_year") or raw.get("fiscalYear") or raw.get("calendarYear") or "").strip(),
                "period_end_date": raw.get("period_end_date") or raw.get("period_end") or raw.get("periodEndDate"),
                "period_key": raw.get("period_key") or raw.get("periodKey"),
                "report_date": raw.get("report_date") or raw.get("reportDate"),
                "eps_current_quarter": current,
                "eps_same_quarter_last_year": previous,
                "eps_growth_yoy_pct": growth,
                "flag": raw.get("flag"),
            }
        )
    return out[:3]


def _coerce_revenue_quarter_history(value: Any) -> list[dict[str, Any]]:
    if value is None or not isinstance(value, list):
        return []
    out: list[dict[str, Any]] = []
    for item in value:
        if hasattr(item, "model_dump"):
            raw = item.model_dump()
        elif isinstance(item, dict):
            raw = item
        else:
            continue
        fiscal_period = str(raw.get("fiscal_period") or raw.get("label") or raw.get("period") or "").strip()
        current = _first_float(raw, "revenue_current_quarter", "current", "revenue", "totalRevenue", "total_revenue")
        previous = _first_float(raw, "revenue_same_quarter_last_year", "previous", "prior", "prior_revenue")
        growth = _computed_eps_growth(current, previous)
        if growth is None and current is None and previous is None:
            growth = _first_float(raw, "revenue_growth_yoy_pct", "growth_pct", "quarterly_revenue_growth_pct", "yoy_growth_pct")
        out.append(
            {
                "fiscal_period": fiscal_period,
                "fiscal_year": str(raw.get("fiscal_year") or raw.get("fiscalYear") or raw.get("calendarYear") or "").strip(),
                "period_end_date": raw.get("period_end_date") or raw.get("period_end") or raw.get("periodEndDate"),
                "period_key": raw.get("period_key") or raw.get("periodKey"),
                "report_date": raw.get("report_date") or raw.get("reportDate"),
                "revenue_current_quarter": current,
                "revenue_same_quarter_last_year": previous,
                "revenue_growth_yoy_pct": growth,
                "flag": raw.get("flag"),
            }
        )
    return out[:3]


def _coerce_annual_eps_history(value: Any) -> list[dict[str, Any]]:
    if value is None or not isinstance(value, list):
        return []
    out: list[dict[str, Any]] = []
    for item in value:
        if hasattr(item, "model_dump"):
            raw = item.model_dump()
        elif isinstance(item, dict):
            raw = item
        else:
            continue
        fiscal_year = str(raw.get("fiscal_year") or raw.get("label") or raw.get("year") or raw.get("calendarYear") or "").strip()
        current = _first_float(
            raw,
            "eps_current_year",
            "current",
            "eps",
            "epsDiluted",
            "epsdiluted",
            "annual_eps",
        )
        previous = _first_float(raw, "eps_previous_year", "previous", "prior", "prior_eps", "previous_eps")
        growth = _computed_eps_growth(current, previous)
        if growth is None and current is None and previous is None:
            growth = _first_float(raw, "eps_growth_yoy_pct", "growth_pct", "annual_eps_growth_pct", "yoy_growth_pct")
        out.append(
            {
                "fiscal_year": fiscal_year,
                "eps_current_year": current,
                "eps_previous_year": previous,
                "eps_growth_yoy_pct": growth,
                "flag": raw.get("flag"),
            }
        )
    return out[:3]


def _coerce_annual_revenue_history(value: Any) -> list[dict[str, Any]]:
    if value is None or not isinstance(value, list):
        return []
    out: list[dict[str, Any]] = []
    for item in value:
        if hasattr(item, "model_dump"):
            raw = item.model_dump()
        elif isinstance(item, dict):
            raw = item
        else:
            continue
        fiscal_year = str(raw.get("fiscal_year") or raw.get("label") or raw.get("year") or raw.get("calendarYear") or "").strip()
        current = _first_float(
            raw,
            "revenue_current_year",
            "current",
            "revenue",
            "totalRevenue",
            "total_revenue",
            "annual_revenue",
        )
        previous = _first_float(raw, "revenue_previous_year", "previous", "prior", "prior_revenue", "previous_revenue")
        growth = _computed_eps_growth(current, previous)
        if growth is None and current is None and previous is None:
            growth = _first_float(
                raw,
                "revenue_growth_yoy_pct",
                "growth_pct",
                "annual_revenue_growth_pct",
                "yoy_growth_pct",
            )
        out.append(
            {
                "fiscal_year": fiscal_year,
                "revenue_current_year": current,
                "revenue_previous_year": previous,
                "revenue_growth_yoy_pct": growth,
                "flag": raw.get("flag"),
            }
        )
    return out[:3]


def _coerce_roe_history(value: Any) -> list[dict[str, Any]]:
    if value is None or not isinstance(value, list):
        return []
    out: list[dict[str, Any]] = []
    for item in value:
        if hasattr(item, "model_dump"):
            raw = item.model_dump()
        elif isinstance(item, dict):
            raw = item
        else:
            continue
        out.append(
            {
                "fiscal_year": str(raw.get("fiscal_year") or raw.get("label") or raw.get("year") or "").strip(),
                "roe_pct": _float_or_none(raw.get("roe_pct", raw.get("growth_pct"))),
                "net_income": _float_or_none(raw.get("net_income", raw.get("current"))),
                "shareholders_equity": _float_or_none(raw.get("shareholders_equity", raw.get("previous"))),
                "flag": raw.get("flag"),
            }
        )
    return out[:3]


def _latest_eps_growth(history: list[dict[str, Any]]) -> float | None:
    for item in history:
        value = _float_or_none(item.get("eps_growth_yoy_pct"))
        if value is not None:
            return value
    return None


def _latest_revenue_growth(history: list[dict[str, Any]]) -> float | None:
    for item in history:
        value = _float_or_none(item.get("revenue_growth_yoy_pct"))
        if value is not None:
            return value
    return None


def _latest_annual_eps_growth(history: list[dict[str, Any]]) -> float | None:
    for item in history:
        value = _float_or_none(item.get("eps_growth_yoy_pct"))
        if value is not None:
            return value
    return None


def _latest_annual_revenue_growth(history: list[dict[str, Any]]) -> float | None:
    for item in history:
        value = _float_or_none(item.get("revenue_growth_yoy_pct"))
        if value is not None:
            return value
    return None


def _computed_eps_growth(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous <= 0:
        return None
    return round((current / previous - 1) * 100, 1)


def _first_float(raw: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _float_or_none(raw.get(key))
        if value is not None:
            return value
    return None


def _single_annual_eps_history(growth_pct: float | None, as_of: date) -> list[dict[str, Any]]:
    growth = _float_or_none(growth_pct)
    if growth is None:
        return []
    return [
        {
            "fiscal_year": str(as_of.year),
            "eps_current_year": None,
            "eps_previous_year": None,
            "eps_growth_yoy_pct": growth,
            "flag": "legacy_scalar",
        }
    ]


def _single_annual_revenue_history(growth_pct: float | None, as_of: date) -> list[dict[str, Any]]:
    growth = _float_or_none(growth_pct)
    if growth is None:
        return []
    return [
        {
            "fiscal_year": str(as_of.year),
            "revenue_current_year": None,
            "revenue_previous_year": None,
            "revenue_growth_yoy_pct": growth,
            "flag": "legacy_scalar",
        }
    ]


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _to_response(result: StockAssessmentResult) -> StockAssessmentResponse:
    fundamentals = result.fundamentals
    return StockAssessmentResponse(
        ticker=result.ticker,
        as_of=result.as_of,
        source=result.source,
        data_status=result.data_status,
        message=result.message,
        verdict_label=result.verdict_label,
        verdict_tone=result.verdict_tone,
        verdict_text=result.verdict_text,
        fundamentals_available=result.fundamentals_available,
        scores=StockAssessmentScores(
            overall=result.scores.overall,
            technical=result.scores.technical,
            fundamental=result.scores.fundamental,
            moving_averages=result.scores.moving_averages,
            chart_behavior=result.scores.chart_behavior,
        ),
        metrics=StockAssessmentMetrics(
            last_close=result.metrics.last_close,
            change_pct=result.metrics.change_pct,
            atr_pct=result.metrics.atr_pct,
            volume_ratio_50d=result.metrics.volume_ratio_50d,
            dollar_volume_mio=result.metrics.dollar_volume_mio,
            cmf_20=result.metrics.cmf_20,
            drawdown_52w_pct=result.metrics.drawdown_52w_pct,
            distance_sma10_pct=result.metrics.distance_sma10_pct,
            distance_ema21_pct=result.metrics.distance_ema21_pct,
            distance_sma50_pct=result.metrics.distance_sma50_pct,
            distance_sma200_pct=result.metrics.distance_sma200_pct,
            rs_rating=result.metrics.rs_rating,
            rs_percentile=result.metrics.rs_percentile,
            beta=result.metrics.beta,
            next_earnings_calendar_days=result.metrics.next_earnings_calendar_days,
            next_earnings_trading_days=result.metrics.next_earnings_trading_days,
        ),
        fundamentals=(
            StockFundamentalsItem(
                ticker=str(fundamentals.get("ticker") or result.ticker),
                as_of=str(fundamentals.get("as_of") or result.as_of),
                source=str(fundamentals.get("source") or ""),
                fiscal_period=str(fundamentals.get("fiscal_period") or ""),
                quarterly_eps_growth_pct=fundamentals.get("quarterly_eps_growth_pct"),
                annual_eps_growth_pct=fundamentals.get("annual_eps_growth_pct"),
                quarterly_revenue_growth_pct=fundamentals.get("quarterly_revenue_growth_pct"),
                annual_revenue_growth_pct=fundamentals.get("annual_revenue_growth_pct"),
                roe_pct=fundamentals.get("roe_pct"),
                profit_margin_pct=fundamentals.get("profit_margin_pct"),
                trailing_eps=fundamentals.get("trailing_eps"),
                quarterly_eps_accelerating=fundamentals.get("quarterly_eps_accelerating"),
                quarterly_revenue_accelerating=fundamentals.get("quarterly_revenue_accelerating"),
                institutional_13f_holders=fundamentals.get("institutional_13f_holders"),
                institutional_holders_delta=fundamentals.get("institutional_holders_delta"),
                institutional_large_holders=fundamentals.get("institutional_large_holders"),
                institutional_large_holders_delta=fundamentals.get("institutional_large_holders_delta"),
                institutional_report_period=fundamentals.get("institutional_report_period"),
                next_earnings_date=fundamentals.get("next_earnings_date"),
                beta=fundamentals.get("beta"),
                eps_quarter_history=fundamentals.get("eps_quarter_history") or [],
                annual_eps_history=fundamentals.get("annual_eps_history") or [],
                revenue_quarter_history=fundamentals.get("revenue_quarter_history") or [],
                annual_revenue_history=fundamentals.get("annual_revenue_history") or [],
                roe_history=fundamentals.get("roe_history") or [],
            )
            if fundamentals
            else None
        ),
        earnings=(
            StockEarningsWarning(
                next_earnings_date=result.earnings.next_earnings_date,
                calendar_days=result.earnings.calendar_days,
                trading_days=result.earnings.trading_days,
                tone=result.earnings.tone,
                message=result.earnings.message,
            )
            if result.earnings
            else None
        ),
        checks=[
            StockAssessmentCheck(
                category=check.category,
                label=check.label,
                passed=check.passed,
                detail=check.detail,
                severity=check.severity,
            )
            for check in result.checks
        ],
        chart_signals=[
            StockAssessmentSignal(
                category=signal.category,
                label=signal.label,
                detail=signal.detail,
                key=signal.key,
                source=signal.source,
                score_relevant=signal.score_relevant,
                display_relevant=signal.display_relevant,
            )
            for signal in result.chart_signals
        ],
        chart_signal_states={
            label: StockAssessmentSignalState(
                active=state.active,
                available=state.available,
                detail=state.detail,
            )
            for label, state in result.chart_signal_states.items()
        },
        drivers=result.drivers,
        warnings=result.warnings,
        overall_v2=dict(result.overall_v2),
        technical_v2=dict(result.technical_v2),
        fundamental_v2=dict(result.fundamental_v2),
        chart_v2=dict(result.chart_v2),
        moving_average_v2=dict(result.moving_average_v2),
        setup=dict(result.setup),
        eligibility=dict(result.eligibility),
    )


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _to_ranking_item(result: StockAssessmentResult, name: str) -> StockAssessmentRankingItem:
    return StockAssessmentRankingItem(
        ticker=result.ticker,
        name=name or result.ticker,
        as_of=result.as_of,
        last_close=result.metrics.last_close,
        verdict_label=result.verdict_label,
        verdict_tone=result.verdict_tone,
        overall_score=result.scores.overall,
        technical_score=result.scores.technical,
        fundamental_score=result.scores.fundamental,
        moving_average_score=result.scores.moving_averages,
        chart_behavior_score=result.scores.chart_behavior,
        overall_status=str(result.overall_v2.get("status") or "available"),
        available_weight=float(result.overall_v2.get("available_weight") or 0.0),
        rs_rating=result.metrics.rs_rating,
        dollar_volume_mio=result.metrics.dollar_volume_mio,
        atr_pct=result.metrics.atr_pct,
        warnings_count=len(result.warnings),
        top_warning=result.warnings[0] if result.warnings else "",
        top_driver=result.drivers[0] if result.drivers else "",
    )


def _to_compare_item(result: StockAssessmentResult, *, name: str, rs_context: dict) -> StockAssessmentCompareItem:
    fundamental_checks = [check for check in result.checks if check.category == "fundamental"]
    technical_checks = [check for check in result.checks if check.category in {"technical", "trend", "risk"}]
    fundamental_counts = _check_counts(fundamental_checks)
    technical_counts = _check_counts(technical_checks)
    chart_counts = {
        "positive": sum(1 for signal in result.chart_signals if signal.category == "positive" and signal.score_relevant),
        "negative": sum(1 for signal in result.chart_signals if signal.category == "negative" and signal.score_relevant),
        "neutral": sum(1 for signal in result.chart_signals if signal.category == "neutral" and signal.source == "price_action"),
    }

    return StockAssessmentCompareItem(
        rank=0,
        ticker=result.ticker,
        name=name or result.ticker,
        as_of=result.as_of,
        source=result.source,
        data_status=result.data_status,
        verdict_label=result.verdict_label,
        verdict_tone=result.verdict_tone,
        overall_score=result.scores.overall,
        technical_score=result.scores.technical,
        fundamental_score=result.scores.fundamental,
        moving_average_score=result.scores.moving_averages,
        chart_behavior_score=result.scores.chart_behavior,
        overall_status=str(result.overall_v2.get("status") or "available"),
        available_weight=float(result.overall_v2.get("available_weight") or 0.0),
        price=result.metrics.last_close,
        perf_1m_pct=_safe_number(rs_context.get("ret_1m_pct")),
        perf_3m_pct=_safe_number(rs_context.get("ret_3m_pct")),
        perf_6m_pct=_safe_number(rs_context.get("ret_6m_pct")),
        drawdown_52w_pct=result.metrics.drawdown_52w_pct,
        atr_pct=result.metrics.atr_pct,
        beta=result.metrics.beta,
        rs_rating=result.metrics.rs_rating,
        above_sma10=_positive_distance(result.metrics.distance_sma10_pct),
        above_ema21=_positive_distance(result.metrics.distance_ema21_pct),
        above_sma50=_positive_distance(result.metrics.distance_sma50_pct),
        above_sma200=_positive_distance(result.metrics.distance_sma200_pct),
        ma_order=_check_passed(result.checks, "MA-Ordnung (21>50>200)"),
        fundamental_criteria_passed=sum(1 for check in fundamental_checks if check.passed),
        fundamental_criteria_total=len(fundamental_checks),
        fundamental_positive=fundamental_counts["positive"],
        fundamental_negative=fundamental_counts["negative"],
        fundamental_neutral=fundamental_counts["neutral"],
        technical_positive=technical_counts["positive"],
        technical_negative=technical_counts["negative"],
        technical_neutral=technical_counts["neutral"],
        chart_positive=chart_counts["positive"],
        chart_negative=chart_counts["negative"],
        chart_neutral=chart_counts["neutral"],
        top_driver=result.drivers[0] if result.drivers else "",
        top_warning=result.warnings[0] if result.warnings else "",
    )


def _parse_compare_tickers(value: str, *, limit: int) -> list[str]:
    normalized: list[str] = []
    for raw in value.replace(";", ",").split(","):
        clean = "".join(char for char in raw.strip().upper() if char.isalnum() or char in {".", "-"})
        if clean and clean not in normalized:
            normalized.append(clean)
        if len(normalized) >= limit:
            break
    return normalized


def _check_counts(checks: list[StockAssessmentCheck]) -> dict[str, int]:
    positive = sum(1 for check in checks if check.passed)
    negative = sum(1 for check in checks if not check.passed and check.severity in {"warning", "critical"})
    neutral = max(len(checks) - positive - negative, 0)
    return {"positive": positive, "negative": negative, "neutral": neutral}


def _check_passed(checks: list[StockAssessmentCheck], label: str) -> bool | None:
    for check in checks:
        if check.label == label:
            return check.passed
    return None


def _positive_distance(value: float | None) -> bool | None:
    if value is None:
        return None
    return value > 0


def _safe_number(value: object) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    return None
