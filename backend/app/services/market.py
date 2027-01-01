from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo
from functools import lru_cache
from itertools import chain
from math import ceil
from app.services.market_calendar import completed_us_market_session, expected_us_market_session, daily_bar_is_final, previous_us_market_session_date

from app.data_sources.finra_margin import FinraMarginDebtUnavailable, fetch_latest_margin_debt_snapshot
from app.domain.market.constants import DEFAULT_MARKET_AMPEL_LOGIC
from app.domain.market.ampel import (
    AMPEL_RULESET_VERSION,
    POWER_TREND_RULESET_VERSION,
    GREEN_CONFIRMATION_DAYS,
    MarketAmpelLogic,
    TrendAmpelBar,
    TrendAmpelPoint,
    compute_trend_ampel,
)
from app.domain.market.constants import (
    DEFAULT_MARKET_UNIVERSE_KEY,
    DEFAULT_MARKET_UNIVERSE_TICKERS,
    EQUAL_WEIGHT_MARKET_TICKERS,
    MARKET_TREND_BENCHMARK,
    SECTOR_ETFS,
    SECTOR_ETF_TICKERS,
)
from app.domain.market.equal_weight_breadth import (
    EqualWeightBreadthStatus,
    compute_equal_weight_breadth_status,
    missing_equal_weight_breadth_status,
)
from app.domain.market.regime import STRESS_VOLATILITY_REGIMES, MarketRegimeInput, classify_market_regime, market_recommendation
from app.domain.market.volatility import (
    VOLATILITY_TICKERS,
    compute_volatility_dashboard,
    summarize_volatility_points,
)
from app.repositories import market as market_repository
from app.services.settings import get_app_settings
from app.repositories.market import (
    BreadthDailyWrite,
    MarketOhlcvPoint,
    MarketPricePoint,
    MarketRepositoryUnavailable,
    MarketSnapshotWrite,
)
from app.schemas import (
    BreadthPoint,
    BreadthResponse,
    KpiCard,
    MarketAmpelChangeCard,
    MarketAmpelChartMarker,
    MarketAmpelChartPoint,
    MarketAmpelCycle,
    MarketAmpelCycleEvent,
    MarketAmpelDistanceTile,
    MarketAmpelHero,
    MarketAmpelLight,
    MarketAmpelPhaseInfo,
    MarketAmpelPowerTrend,
    MarketAmpelRecovery,
    MarketAmpelResponse,
    MarketAmpelWarningCheck,
    MarketBreadthOverviewPoint,
    MarketBreadthOverviewResponse,
    MarketBreadthSignal,
    MarketDeepAnalysisCheck,
    MarketDeepAnalysisMetric,
    MarketDeepAnalysisPoint,
    MarketDeepAnalysisResponse,
    MarketDiagnosticCheck,
    MarketDiagnosticsResponse,
    MarketIntermarketItem,
    MarketOverviewResponse,
    MarketSectorRotationGroup,
    MarketSectorRotationItem,
    MarketTrendAmpel,
    MarketTrendQuality,
    MarketTrendQualityCheck,
    SectorRankingPoint,
    SectorRankingResponse,
    SectorRankingRow,
    VolatilityPoint,
    VolatilityResponse,
    VolatilityStatusCard,
)


MARKET_AMPEL_INDEXES = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq Composite",
    "^RUT": "Russell 2000",
}
INTERMARKET_INDEXES = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq Composite",
    "^DJI": "Dow Jones",
    "^RUT": "Russell 2000",
}
DEFENSIVE_SECTOR_TICKERS = ("XLU", "XLP")
OFFENSIVE_SECTOR_TICKERS = ("XLK", "XLY")


@dataclass(frozen=True)
class BreadthComputationPoint:
    universe: str
    date: date
    advancers: int
    decliners: int
    ad_line: float
    mcclellan: float
    pct_above_20sma: float | None
    pct_above_50sma: float | None
    pct_above_200sma: float | None
    new_highs: int
    new_lows: int
    coverage_ratio: float
    universe_size: int
    loaded_universe: int
    covered_count: int
    valid_for_50sma: int
    valid_for_200sma: int
    up_volume: float | None = None
    down_volume: float | None = None
    up_down_volume_ratio: float | None = None
    valid_for_nhnl: int = 0


def _selected_market_ampel_logic() -> MarketAmpelLogic:
    try:
        value = get_app_settings().market_ampel_logic
    except Exception:
        return DEFAULT_MARKET_AMPEL_LOGIC
    return value if value in ("current", "ibd") else DEFAULT_MARKET_AMPEL_LOGIC


def get_market_overview(*, ticker: str = MARKET_TREND_BENCHMARK) -> MarketOverviewResponse:
    clean_ticker = _normalize_ampel_ticker(ticker)
    try:
        snapshot = market_repository.get_latest_market_snapshot()
    except MarketRepositoryUnavailable:
        snapshot = None

    if snapshot is None:
        return _missing_market_overview()

    logic = _selected_market_ampel_logic()
    trend_ampel = _market_trend_ampel_for_ticker(clean_ticker, lookback_days=550, logic=logic)
    return _build_market_overview_response(clean_ticker, snapshot, trend_ampel, logic=logic)


def _build_market_overview_response(
    clean_ticker, snapshot, trend_ampel, *, logic: MarketAmpelLogic = DEFAULT_MARKET_AMPEL_LOGIC,
) -> MarketOverviewResponse:
    metrics = snapshot.metrics_json or {}
    if trend_ampel is None and clean_ticker == MARKET_TREND_BENCHMARK:
        trend_ampel = _trend_ampel_from_metrics(metrics)
        snapshot_logic = trend_ampel.logic if trend_ampel else metrics.get("market_ampel_logic", "current")
        if snapshot_logic != logic or (logic == "ibd" and (trend_ampel is None or trend_ampel.ruleset_version != AMPEL_RULESET_VERSION)):
            response = _missing_market_overview()
            response.message = "Keine bestätigte Kursberechnung für die gewählte Marktampel-Logik verfügbar."
            return response
    phase = trend_ampel.phase if trend_ampel else _normalize_phase(snapshot.ampel_phase)
    return MarketOverviewResponse(
        as_of=trend_ampel.as_of if trend_ampel else snapshot.date.isoformat(),
        as_of_time="",
        source="database",
        data_status=_data_status_for_date(date.fromisoformat(trend_ampel.as_of) if trend_ampel else snapshot.date),
        message=_market_snapshot_message(snapshot.date, metrics, index_ticker=clean_ticker),
        phase=phase,
        phase_label=trend_ampel.phase_label if trend_ampel else _phase_label(phase),
        action=_overview_action(phase=phase, snapshot=snapshot, metrics=metrics, trend_ampel=trend_ampel),
        warning_count=snapshot.warning_count,
        breadth_mode=_normalize_breadth_mode(snapshot.breadth_mode),
        volatility_regime=snapshot.volatility_regime or "Nicht berechnet",
        trend_ampel=trend_ampel,
        kpis=_kpis_from_metrics(metrics),
    )


def get_market_ampel(
    *,
    ticker: str = MARKET_TREND_BENCHMARK,
    days: int = 90,
) -> MarketAmpelResponse:
    clean_ticker = _normalize_ampel_ticker(ticker)
    clean_days = max(30, min(240, int(days)))
    ampel_logic = _selected_market_ampel_logic()
    start_date = date(1900, 1, 1)
    bars, used_ticker = _load_cached_index_ohlcv(clean_ticker, start_date=start_date)

    if len(bars) < 2:
        return _missing_market_ampel(clean_ticker, logic=ampel_logic)

    all_points = _cached_ampel_calculation(
        tuple(_trend_bar_from_ohlcv(point) for point in bars), clean_ticker, ampel_logic
    )
    confirmed_bars = _confirmed_ampel_bars(bars)
    points = list(
        _cached_ampel_calculation(
            tuple(_trend_bar_from_ohlcv(p) for p in confirmed_bars), clean_ticker, ampel_logic
        )
    )
    if not points:
        return _missing_market_ampel(clean_ticker, logic=ampel_logic)

    try:
        snapshot = market_repository.get_latest_market_snapshot()
    except MarketRepositoryUnavailable:
        snapshot = None
    trend_ampel = _trend_ampel_from_points(points, ticker=clean_ticker)
    overview = (
        _build_market_overview_response(clean_ticker, snapshot, trend_ampel, logic=ampel_logic)
        if snapshot is not None
        else _missing_market_overview()
    )
    overview.as_of_time = bars[-1].fetched_at.isoformat() if bars[-1].fetched_at else ""
    component_errors = []
    volatility = _optional_market_component("Volatilität", get_volatility, _empty_volatility(), component_errors)
    intermarket = _optional_market_component("Intermarket", _cached_intermarket_divergence, [], component_errors)
    rotation_groups, defensive_lead, defensive_spread = _optional_market_component(
        "Sektorrotation", _cached_sector_rotation, ([], None, None), component_errors)
    if volatility.source == "missing":
        component_errors.append("Volatilität: keine Daten")
    if not intermarket:
        component_errors.append("Intermarket: keine Daten")
    if not rotation_groups:
        component_errors.append("Sektorrotation: keine Daten")
    if ampel_logic == "ibd":
        incomplete_days = sum(not point.price_data_complete for point in points[-50:])
        if incomplete_days:
            component_errors.append(f"OHLC-Daten: {incomplete_days} unvollständige Tage in den letzten 50 Sitzungen")
        if any(point.volume is None or point.volume <= 0 for point in points[-2:]):
            component_errors.append("Indexvolumen: heutiger oder vorheriger bestätigter Wert fehlt; kein neues volumenabhängiges Signal möglich")
    response = build_market_ampel_response(
        ticker=clean_ticker,
        name=MARKET_AMPEL_INDEXES.get(clean_ticker, clean_ticker),
        points=points,
        days=clean_days,
        price_ticker=used_ticker,
        overview=overview,
        volatility=volatility,
        intermarket=intermarket,
        rotation_groups=rotation_groups,
        defensive_lead=defensive_lead,
        defensive_spread_pct=defensive_spread,
        logic=ampel_logic,
    )
    response.component_errors = component_errors
    if component_errors and response.data_status != "missing":
        response.data_status = "partial"
        response.message += " Teilweise verfügbar: " + "; ".join(component_errors)
    response.chart_points = _ampel_chart_points(all_points[-clean_days:])
    response.confirmed_as_of = points[-1].date
    response.quote_as_of = all_points[-1].date
    response.intraday = all_points[-1].date > points[-1].date
    if response.intraday:
        quote_card = _ampel_change_cards(
            latest=all_points[-1], previous=all_points[-2] if len(all_points) > 1 else None,
            warning_count=response.warning_count, breadth_mode=overview.breadth_mode,
            volatility=volatility, index_name=response.name, as_of_time=overview.as_of_time,
        )[0]
        quote_card.detail = quote_card.detail.replace("Schlusskurs", "Vorlaeufiger Kurs")
        response.change_cards = [quote_card, *[c for c in response.change_cards if not c.title.startswith("Heute ")]]
    return response


def _cached_ampel_calculation(
    bars: tuple[TrendAmpelBar, ...],
    ticker: str,
    logic: MarketAmpelLogic,
) -> tuple[TrendAmpelPoint, ...]:
    return _versioned_ampel_calculation(bars, ticker, logic, AMPEL_RULESET_VERSION, POWER_TREND_RULESET_VERSION)


@lru_cache(maxsize=24)
def _versioned_ampel_calculation(bars, ticker, logic, ruleset_version, powertrend_ruleset_version):
    return tuple(
        compute_trend_ampel(
            bars,
            over_50_warning_pct=7.0 if ticker == "^IXIC" else 5.0,
            logic=logic,
        )
    )


def _confirmed_ampel_bars(bars):
    # Stop at the first unconfirmed session: skipping it would join nonconsecutive days.
    completed = completed_us_market_session()
    confirmed = []
    for bar in bars:
        if not daily_bar_is_final(bar.date, bar.fetched_at, completed=completed):
            break
        confirmed.append(bar)
    return confirmed


def build_market_ampel_response(
    *,
    ticker: str,
    name: str,
    points: Sequence[TrendAmpelPoint],
    days: int,
    price_ticker: str | None = None,
    overview: MarketOverviewResponse,
    volatility: VolatilityResponse,
    intermarket: list[MarketIntermarketItem],
    rotation_groups: list[MarketSectorRotationGroup],
    defensive_lead: bool | None,
    defensive_spread_pct: float | None,
    logic: MarketAmpelLogic = DEFAULT_MARKET_AMPEL_LOGIC,
) -> MarketAmpelResponse:
    latest = points[-1]
    previous = points[-2] if len(points) >= 2 else None
    anchor_date, floor_mark, startschuss_low = latest.anchor_date, latest.floor_mark, latest.startschuss_low
    cycle_events = _cycle_events(points)
    anchor_index = _index_for_date(points, anchor_date)
    vix_regime = _volatility_card_status(volatility, "VIX Regime")
    warning_checks = _build_ampel_warning_checks(
        points=points,
        latest=latest,
        intermarket=intermarket,
        defensive_lead=defensive_lead,
        defensive_spread_pct=defensive_spread_pct,
        index_name=name,
    )
    warning_count = sum(1 for item in warning_checks if item.active_warning)
    phase_info = _ampel_phase_info(
        latest,
        points=points,
        anchor_date=anchor_date,
        floor_mark=floor_mark,
        startschuss_low=startschuss_low,
        logic=logic,
    )
    chart_points = _ampel_chart_points(points[-days:])
    return MarketAmpelResponse(
        ruleset_version=AMPEL_RULESET_VERSION,
        market_status=_early_market_status(latest),
        trend_quality=_trend_quality_response(latest),
        active_dist_count=latest.active_dist_count,
        rolling_dist_count_25=latest.rolling_dist_count_25,
        distribution_cycle_start_date=latest.distribution_cycle_start_date,
        rule_origin="user_approved_ibd_webster_dashboard" if logic == "ibd" else "legacy_book",
        rule_notes=_ampel_rule_notes(logic),
        recovery=_ampel_recovery(points, anchor_index, logic=logic),
        logic=logic,
        as_of=latest.date,
        as_of_time=overview.as_of_time,
        ticker=ticker,
        name=name,
        source="database",
        data_status=_ampel_data_status(date.fromisoformat(latest.date), ticker=ticker, price_ticker=price_ticker),
        message=_ampel_data_message(ticker=ticker, price_ticker=price_ticker),
        warning_count=warning_count,
        breadth_mode=overview.breadth_mode,
        volatility_regime=volatility.regime,
        vix_regime=vix_regime,
        hero=MarketAmpelHero(
            mode=phase_info.label,
            tone=phase_info.tone,
            action=phase_info.action,
            reasons=_ampel_reasons(
                latest,
                warning_count=warning_count,
                breadth_mode=overview.breadth_mode,
                vix_regime=vix_regime,
                anchor_date=anchor_date,
                floor_mark=floor_mark,
                startschuss_low=startschuss_low,
            ),
        ),
        phase_info=phase_info,
        lights=_ampel_lights(latest.phase, logic=logic, anchor_active=latest.anchor_date is not None),
        cycle=_ampel_cycle(
            latest,
            rally_day=len(points) - anchor_index if anchor_index is not None else None,
            last_event=cycle_events[-1] if cycle_events else None,
        ),
        cycle_events=cycle_events,
        change_cards=_ampel_change_cards(
            latest=latest,
            previous=previous,
            warning_count=warning_count,
            breadth_mode=overview.breadth_mode,
            volatility=volatility,
            index_name=name,
            as_of_time=overview.as_of_time,
        ),
        distance_tiles=_ampel_distance_tiles(latest, index_name=name),
        warning_checks=warning_checks,
        chart_points=chart_points,
        chart_markers=_ampel_chart_markers(chart_points, latest, anchor_date=anchor_date, floor_mark=floor_mark),
        powertrend=_powertrend_response(latest, enabled=logic == "ibd"),
    )


def _early_market_status(point: TrendAmpelPoint) -> str:
    return {
        "rot": "rally_attempt" if point.anchor_date else "correction",
        "gruen": "confirmed_uptrend", "aufwaertstrend": "confirmed_uptrend",
        "gelb_startschuss": "ftd_pending_confirmation",
        "gelb_rally_unter_druck": "rally_under_pressure",
        "gelb_trend_unter_druck": "uptrend_under_pressure",
    }.get(point.phase, "neutral")


def _trend_quality_response(point: TrendAmpelPoint) -> MarketTrendQuality:
    checks = [
        ("close_above_21", "Schluss über 21-EMA", point.close is not None and point.ema21 is not None and point.close > point.ema21, _format_number(point.ema21)),
        ("close_above_200", "Schluss über 200-SMA", point.close is not None and point.sma200 is not None and point.close > point.sma200, _format_number(point.sma200)),
        ("three_lows_above_21", "Drei Tagestiefs über 21-EMA", point.consec_low_above_21 >= 3, f"{min(3, point.consec_low_above_21)}/3 Sitzungen"),
        ("three_lows_above_50", "Drei Tagestiefs über 50-SMA", point.consec_low_above_50 >= 3, f"{min(3, point.consec_low_above_50)}/3 Sitzungen"),
        ("ma_order", "Drei Sitzungen korrekte MA-Ordnung", point.ma_order_streak >= 3, "21-EMA > 50-SMA > 200-SMA"),
        ("ema21_rising", "21-EMA steigt", point.ema21_rising is True, "Gegenüber fünf Sitzungen zuvor"),
        ("sma50_rising", "50-SMA steigt", point.sma50_rising is True, "Gegenüber zehn Sitzungen zuvor"),
        ("up_structure", "Bestätigte Aufwärtsstruktur", point.market_structure == "up", _market_structure_label(point.market_structure)),
    ]
    passed = sum(bool(ok) for _, _, ok, _ in checks)
    confirmed = passed == len(checks) and point.price_data_complete
    return MarketTrendQuality(
        confirmed=confirmed, as_of=point.date, confirmed_since=point.trend_quality_since,
        established_since=point.established_since,
        label="Streng bestätigt" if confirmed else "Noch nicht vollständig bestätigt",
        passed_count=passed, total_count=len(checks),
        checks=[MarketTrendQualityCheck(code=code, label=label, passed=bool(ok), detail=detail)
                for code, label, ok, detail in checks],
    )


def _ampel_rule_notes(logic: MarketAmpelLogic) -> list[str]:
    if logic != "ibd":
        return ["Standardvariante mit bisheriger Buch-Bestätigungskette."]
    return [
        "Eigener regelbasierter Ansatz nach gewählten IBD- und Webster-Regeln; keine vollständige Nachbildung der redaktionellen IBD-Markteinschätzung.",
        "Jeder Index wird ausschließlich aus seinen eigenen Kursen und Volumina bestätigt.",
        "Startschuss: ab Rallytag 4, mindestens +1% und höheres positives Indexvolumen als am Vortag. Die feste 1%-Schwelle ist eine gewählte Buchregel.",
        "Distribution: mindestens -0,2% und höheres positives Vortagsvergleichsvolumen. Ab erstem Startschuss eigener Zykluszähler; Ende nach 25 Sitzungen oder dauerhaft bei mindestens +5% im späteren Tageshoch.",
        "Korrekturerkennung, 10%-Risikogrenze und strenge Trendqualität sind eigene Dashboard-Regeln.",
        "Powertrend-Druckphase mit vollständiger 10/5-Wiederqualifikation ist eine Dashboard-Ergänzung. Formales Ende: 21-EMA unter 50-SMA und negativer Tagesabschluss.",
        "Stalling Days bleiben separate Warnungen und werden nicht als Distributionstage gezählt.",
    ]


def _powertrend_response(latest: TrendAmpelPoint, *, enabled: bool) -> MarketAmpelPowerTrend:
    if not enabled:
        return MarketAmpelPowerTrend(enabled=False)
    return MarketAmpelPowerTrend(
        enabled=True,
        ruleset_version=POWER_TREND_RULESET_VERSION,
        state=latest.powertrend_state,
        formal_active=latest.powertrend_formally_active,
        start_date=latest.powertrend_start_date,
        pressure_since=latest.powertrend_pressure_since,
        low_above_21_streak=latest.powertrend_low_above_21_streak,
        ema21_over_50_streak=latest.powertrend_ema21_over_50_streak,
        sma50_rising_1d=bool(latest.powertrend_sma50_rising_1d),
        positive_or_flat_day=bool(latest.powertrend_positive_or_flat_day),
        reason=latest.powertrend_reason or "",
    )


def get_breadth(universe: str = DEFAULT_MARKET_UNIVERSE_KEY, *, limit: int = 160) -> BreadthResponse:
    try:
        rows = market_repository.list_breadth_daily(universe=universe, limit=limit)
    except MarketRepositoryUnavailable:
        rows = []

    if not rows:
        return _missing_breadth(universe)

    points = [
        BreadthPoint(
            date=row.date.isoformat(),
            advancers=row.advancers,
            decliners=row.decliners,
            ad_line=float(row.ad_line or 0),
            mcclellan=float(row.mcclellan or 0),
            pct_above_50sma=float(row.pct_above_50sma or 0),
            pct_above_200sma=float(row.pct_above_200sma or 0),
            new_highs=int(row.new_highs or 0),
            new_lows=int(row.new_lows or 0),
        )
        for row in rows
    ]
    latest_meta = _breadth_metadata_with_legacy_fallback(rows)
    requested_universe = _metadata_int(latest_meta, "universe_size", "requested_universe")
    loaded_universe = _metadata_int(latest_meta, "loaded_universe", "covered_count")
    return BreadthResponse(
        as_of=points[-1].date,
        universe=universe,
        source="database",
        data_status=_data_status_for_date(rows[-1].date),
        message=_breadth_message(rows[-1].date, latest_meta),
        coverage_ratio=float(latest_meta.get("coverage_ratio") or 0),
        loaded_universe=loaded_universe,
        requested_universe=requested_universe or None,
        daily_covered_count=_metadata_int(latest_meta, "daily_covered_count", "covered_count"),
        valid_for_50sma=_metadata_int(latest_meta, "valid_for_50sma"),
        valid_for_200sma=_metadata_int(latest_meta, "valid_for_200sma"),
        nhnl_uses_intraday=bool(latest_meta.get("nhnl_uses_intraday")),
        points=points,
    )


def get_market_breadth_overview(
    universe: str = DEFAULT_MARKET_UNIVERSE_KEY,
    *,
    limit: int = 260,
    index_ticker: str = MARKET_TREND_BENCHMARK,
) -> MarketBreadthOverviewResponse:
    clean_index_ticker = _normalize_ampel_ticker(index_ticker)
    clean_limit = max(60, min(500, int(limit)))
    try:
        rows = market_repository.list_breadth_daily(universe=universe, limit=clean_limit)
    except MarketRepositoryUnavailable:
        rows = []

    if not rows:
        return _missing_market_breadth_overview(universe)

    points = _market_breadth_overview_points(rows)
    if not points:
        return _missing_market_breadth_overview(universe)

    latest = points[-1]
    latest_row = rows[-1]
    latest_meta = _breadth_metadata_with_legacy_fallback(rows)
    requested_universe = _metadata_int(latest_meta, "universe_size", "requested_universe") or None
    loaded_universe = _metadata_int(latest_meta, "loaded_universe", "covered_count")
    coverage_ratio = float(latest_meta.get("coverage_ratio") or 0)
    index_at_high, ad_at_high, ad_divergence_detail = _index_ad_confirmation(points, index_ticker=clean_index_ticker)
    signals = [
        _russell_breadth_signal(),
        _equal_weight_breadth_signal(),
        _advance_decline_line_signal(
            latest,
            index_ticker=clean_index_ticker,
            index_at_high=index_at_high,
            ad_at_high=ad_at_high,
            detail=ad_divergence_detail,
        ),
        _advance_decline_ratio_signal(latest),
        _up_down_volume_signal(latest),
        _mcclellan_signal(latest),
        _new_high_low_signal(latest),
        _moving_average_participation_signal(latest, latest_meta),
        _deemer_signal(latest),
    ]
    message = (
        "Marktbreite bündelt Russell-vs-S&P, Equal-Weight-ETFs, A/D, Volumen, McClellan, "
        "NH/NL, gleitende Durchschnitte und Deemer Ratio. Alle Werte stammen aus dem vorberechneten Cache."
    )
    from app.services.freshness import TARGET_PRICE_COVERAGE, breadth_snapshot_is_current

    now = datetime.now(UTC)
    session = expected_us_market_session(now)
    intraday = latest_meta.get("session_phase") == "intraday"
    return MarketBreadthOverviewResponse(
        as_of=latest.date,
        intraday=intraday,
        universe=universe,
        source="database",
        observed_at=latest_meta.get("observed_at"),
        data_status="fresh" if breadth_snapshot_is_current(latest_row.date, latest_meta, session, now) else "stale",
        message=message,
        coverage_ratio=coverage_ratio,
        coverage_target_ratio=TARGET_PRICE_COVERAGE,
        loaded_universe=loaded_universe,
        covered_universe=latest_meta.get("daily_covered_count"),
        requested_universe=requested_universe,
        signals=signals,
        points=points[-clean_limit:],
    )


def get_market_deep_analysis(
    universe: str = DEFAULT_MARKET_UNIVERSE_KEY,
    *,
    limit: int = 260,
    index_ticker: str = MARKET_TREND_BENCHMARK,
) -> MarketDeepAnalysisResponse:
    clean_index_ticker = _normalize_ampel_ticker(index_ticker)
    clean_limit = max(60, min(500, int(limit)))
    try:
        rows = market_repository.list_breadth_daily(universe=universe, limit=clean_limit)
    except MarketRepositoryUnavailable:
        rows = []

    if len(rows) <= 20:
        return _missing_market_deep_analysis(universe)

    points = _deep_analysis_points(rows)
    valid_points = [point for point in points if point.mcclellan is not None or point.pct_above_50sma is not None]
    if not valid_points:
        return _missing_market_deep_analysis(universe)

    latest = valid_points[-1]
    latest_row = rows[-1]
    latest_meta = _breadth_metadata_with_legacy_fallback(rows)
    requested_universe_raw = _metadata_int(latest_meta, "universe_size", "requested_universe")
    requested_universe = requested_universe_raw or None
    loaded_universe = _metadata_int(latest_meta, "loaded_universe", "covered_count")
    daily_covered_count = _metadata_int(latest_meta, "daily_covered_count", "covered_count")
    valid_for_50sma = _metadata_int(latest_meta, "valid_for_50sma")
    valid_for_200sma = _metadata_int(latest_meta, "valid_for_200sma")
    nhnl_uses_intraday = bool(latest_meta.get("nhnl_uses_intraday"))
    coverage_ratio = float(latest_meta.get("coverage_ratio") or 0)
    min_required = max(350, int((requested_universe or 0) * 0.18))
    if requested_universe and loaded_universe < min_required:
        return _missing_market_deep_analysis(
            universe,
            message=(
                "Tiefenanalyse ist unvollständig. Das gespeicherte Universe enthält nur "
                f"{loaded_universe}/{requested_universe} auswertbare Titel; benötigt werden mindestens {min_required}. "
                "Starte auf der Jobs-Seite 'Alles initialisieren'."
            ),
            coverage_ratio=coverage_ratio,
            loaded_universe=loaded_universe,
            requested_universe=requested_universe,
            daily_covered_count=daily_covered_count,
            valid_for_50sma=valid_for_50sma,
            valid_for_200sma=valid_for_200sma,
            nhnl_uses_intraday=nhnl_uses_intraday,
        )
    index_at_high, ad_at_high, index_ad_detail = _index_ad_confirmation(points, index_ticker=clean_index_ticker)
    p50_divergence = bool(index_at_high and latest.pct_above_50sma is not None and latest.pct_above_50sma < 70)
    recent_thrust = any((point.deemer_ratio or 0) > 1.97 for point in valid_points[-20:])

    metrics = [
        MarketDeepAnalysisMetric(
            label="McClellan Osc.",
            value=_format_number(latest.mcclellan, digits=1),
            detail=_mcclellan_label(latest.mcclellan),
            tone=_tone_for_mcclellan(latest.mcclellan),
        ),
        MarketDeepAnalysisMetric(
            label="NH/NL Ratio",
            value=_format_number(latest.nh_nl_ratio, digits=2) if latest.nh_nl_ratio is not None else f"{latest.new_highs}/{latest.new_lows}",
            detail=f"{latest.new_highs} Hochs / {latest.new_lows} Tiefs",
            tone=_tone_for_ratio(latest.nh_nl_ratio, good=1.0, warning=0.5),
        ),
        MarketDeepAnalysisMetric(
            label="% > 50-SMA",
            value=_format_optional_pct(latest.pct_above_50sma),
            detail="Überhitzt >70%, schwach <30%",
            tone=_tone_for_deep_pct(latest.pct_above_50sma, good=70, warning=30),
        ),
        MarketDeepAnalysisMetric(
            label="% > 200-SMA",
            value=_format_optional_pct(latest.pct_above_200sma),
            detail="Langfristige Marktteilnahme",
            tone=_tone_for_deep_pct(latest.pct_above_200sma, good=55, warning=40),
        ),
        MarketDeepAnalysisMetric(
            label="Deemer Ratio",
            value=_format_number(latest.deemer_ratio, digits=2),
            detail=_deemer_label(latest.deemer_ratio),
            tone=_tone_for_deemer(latest.deemer_ratio),
        ),
    ]
    checks = [
        MarketDeepAnalysisCheck(
            label="Keine Divergenz Index vs. A/D-Linie",
            passed=not (index_at_high and not ad_at_high),
            detail=index_ad_detail,
            tone="good" if not (index_at_high and not ad_at_high) else "warning",
        ),
        MarketDeepAnalysisCheck(
            label="Keine % > 50-SMA Divergenz",
            passed=not p50_divergence,
            detail=(
                f"Divergenz: {latest.pct_above_50sma:.0f}% < 70%"
                if p50_divergence and latest.pct_above_50sma is not None
                else f"{latest.pct_above_50sma:.0f}% >= 70% - OK"
                if latest.pct_above_50sma is not None
                else "n/a"
            ),
            tone="good" if not p50_divergence else "warning",
        ),
        MarketDeepAnalysisCheck(
            label="McClellan > 0",
            passed=bool(latest.mcclellan is not None and latest.mcclellan > 0),
            detail=f"McClellan: {_format_number(latest.mcclellan, digits=1)}",
            tone="good" if latest.mcclellan is not None and latest.mcclellan > 0 else "warning",
        ),
        MarketDeepAnalysisCheck(
            label="% über 50-SMA > 70%",
            passed=bool(latest.pct_above_50sma is not None and latest.pct_above_50sma > 70),
            detail=_format_optional_pct(latest.pct_above_50sma),
            tone="good" if latest.pct_above_50sma is not None and latest.pct_above_50sma > 70 else "warning",
        ),
        MarketDeepAnalysisCheck(
            label="NH/NL Ratio > 1",
            passed=bool(latest.nh_nl_ratio is not None and latest.nh_nl_ratio > 1),
            detail=f"Ratio: {_format_number(latest.nh_nl_ratio, digits=1)}",
            tone="good" if latest.nh_nl_ratio is not None and latest.nh_nl_ratio > 1 else "warning",
        ),
        MarketDeepAnalysisCheck(
            label="Deemer Ratio >= 1.97 (Breakaway)",
            passed=bool(latest.deemer_ratio is not None and latest.deemer_ratio >= 1.97),
            detail=f"Ratio: {_format_number(latest.deemer_ratio, digits=2)} · {_deemer_label(latest.deemer_ratio)}",
            tone="good" if latest.deemer_ratio is not None and latest.deemer_ratio >= 1.97 else "warning",
        ),
    ]
    if recent_thrust:
        checks.append(
            MarketDeepAnalysisCheck(
                label="Breitenschub in den letzten 20 Tagen",
                passed=True,
                detail="Deemer Ratio > 1.97 erkannt.",
                tone="good",
            )
        )

    nhnl_note = "NH/NL auf Tageshoch/-tief" if nhnl_uses_intraday else "NH/NL fallback auf Schlusskurs"
    message = (
        "Tiefenanalyse aus gespeicherten Breadth-Daten; "
        f"{nhnl_note}; Deemer nutzt aktuell Advancer/Decliner als Volumen-Proxy."
    )
    if requested_universe and loaded_universe and loaded_universe < requested_universe * 0.8:
        message = (
            f"Universe-Abdeckung unter 80% ({loaded_universe}/{requested_universe}). "
            "Tiefenanalyse läuft mit den verfügbaren gespeicherten Kursdaten."
        )

    return MarketDeepAnalysisResponse(
        as_of=latest.date,
        source="database",
        data_status=_data_status_for_date(latest_row.date),
        message=message,
        universe=universe,
        coverage_ratio=coverage_ratio,
        loaded_universe=loaded_universe,
        requested_universe=requested_universe,
        daily_covered_count=daily_covered_count,
        valid_for_50sma=valid_for_50sma,
        valid_for_200sma=valid_for_200sma,
        nhnl_uses_intraday=nhnl_uses_intraday,
        metrics=metrics,
        checks=checks,
        points=points[-clean_limit:],
    )


def _missing_market_overview() -> MarketOverviewResponse:
    return MarketOverviewResponse(
        as_of=date.today().isoformat(),
        source="missing",
        data_status="missing",
        message="Keine Market-Snapshots im Cache. Starte Marktdaten, Market Breadth und RS Ratings über die Jobs-Seite.",
        phase="neutral",
        phase_label="Nicht berechnet",
        action="Marktdaten initial laden, bevor Marktampel und Risikoanalyse bewertet werden.",
        warning_count=0,
        breadth_mode="wachsam",
        volatility_regime="Nicht berechnet",
        trend_ampel=None,
        kpis=[
            KpiCard(label="S&P 500", value="-", detail="Price Cache fehlt", tone="neutral"),
            KpiCard(label="Nasdaq", value="-", detail="Price Cache fehlt", tone="neutral"),
            KpiCard(label="Breadth", value="-", detail="Breadth-Job fehlt", tone="warning"),
            KpiCard(label="Volatilität", value="-", detail="Volatilitätsdaten fehlen", tone="warning"),
        ],
    )


def _missing_breadth(universe: str) -> BreadthResponse:
    return BreadthResponse(
        as_of=date.today().isoformat(),
        universe=universe,
        source="missing",
        data_status="missing",
        message="Keine Breadth-Werte im Cache. Starte zuerst refresh_prices und danach refresh_breadth.",
        coverage_ratio=0.0,
        points=[],
    )


def _missing_market_breadth_overview(universe: str) -> MarketBreadthOverviewResponse:
    return MarketBreadthOverviewResponse(
        as_of=date.today().isoformat(),
        universe=universe,
        source="missing",
        data_status="missing",
        message="Keine Marktbreite-Daten im Cache. Starte Smart-Aktualisieren oder refresh_breadth.",
        coverage_ratio=0.0,
        loaded_universe=0,
        requested_universe=None,
        signals=[],
        points=[],
    )


def _market_breadth_overview_points(rows: Sequence) -> list[MarketBreadthOverviewPoint]:
    points: list[MarketBreadthOverviewPoint] = []
    advancer_window: list[int] = []
    decliner_window: list[int] = []
    for row in rows:
        metadata = row.metadata_json or {}
        advancers = int(row.advancers or 0)
        decliners = int(row.decliners or 0)
        advancer_window.append(advancers)
        decliner_window.append(decliners)
        if len(advancer_window) > 10:
            advancer_window.pop(0)
            decliner_window.pop(0)
        deemer_ratio = None
        if len(advancer_window) >= 10 and sum(decliner_window) > 0:
            deemer_ratio = sum(advancer_window) / sum(decliner_window)
        new_highs = int(row.new_highs or 0)
        new_lows = int(row.new_lows or 0)
        points.append(
            MarketBreadthOverviewPoint(
                date=row.date.isoformat(),
                advancers=advancers,
                decliners=decliners,
                advance_decline_ratio=_safe_ratio(advancers, decliners),
                ad_line=float(row.ad_line) if row.ad_line is not None else None,
                mcclellan=float(row.mcclellan) if row.mcclellan is not None else None,
                new_highs=new_highs,
                new_lows=new_lows,
                nh_nl_ratio=_safe_ratio(new_highs, new_lows),
                pct_above_20sma=float(row.pct_above_20sma) if row.pct_above_20sma is not None else None,
                pct_above_50sma=float(row.pct_above_50sma) if row.pct_above_50sma is not None else None,
                pct_above_200sma=float(row.pct_above_200sma) if row.pct_above_200sma is not None else None,
                up_volume=_metadata_float(metadata, "up_volume"),
                down_volume=_metadata_float(metadata, "down_volume"),
                up_down_volume_ratio=_metadata_float(metadata, "up_down_volume_ratio"),
                deemer_ratio=deemer_ratio,
            )
        )
    return points


def _russell_breadth_signal() -> MarketBreadthSignal:
    start_date = date.today() - timedelta(days=140)
    rut_rows, rut_used = _load_cached_index_ohlcv("^RUT", start_date=start_date)
    spx_rows, spx_used = _load_cached_index_ohlcv("^GSPC", start_date=start_date)
    rut_return = _period_return_pct(rut_rows, days=20)
    spx_return = _period_return_pct(spx_rows, days=20)
    relative = rut_return - spx_return if rut_return is not None and spx_return is not None else None
    if relative is None:
        value = "n/a"
        tone = "neutral"
        status = "Indexdaten fehlen"
        comment = "Russell-vs-S&P kann erst bewertet werden, wenn ^RUT/IWM und ^GSPC/SPY im Price Cache liegen."
    elif relative > 1.0:
        value = "Besser"
        tone = "good"
        status = f"Russell läuft {relative:+.1f} Prozentpunkte stärker als der S&P 500."
        comment = "Ein starker Russell 2000 wird als positives Marktbreite-Signal gewertet, weil Small Caps breite Teilnahme bestätigen."
    elif relative < -1.0:
        value = "Schlechter"
        tone = "bad"
        status = f"Russell läuft {relative:+.1f} Prozentpunkte schwächer als der S&P 500."
        comment = "Ein schwacher Russell 2000 spricht gegen breite Marktteilnahme und ist ein Warnsignal für enge Führerschaft."
    else:
        value = "Gleich"
        tone = "neutral"
        status = f"Russell und S&P 500 laufen ähnlich ({relative:+.1f} Prozentpunkte Differenz)."
        comment = "Neutrales Marktbreite-Signal: Small Caps bestätigen den Markt nicht klar, widersprechen ihm aber auch nicht deutlich."
    return MarketBreadthSignal(
        key="russell_vs_sp500",
        title="Russell 2000 vs. S&P 500",
        value=value,
        detail=status,
        tone=tone,
        comment=comment,
        metrics={
            "russell_ticker": rut_used,
            "sp500_ticker": spx_used,
            "russell_return_20d_pct": _round_optional(rut_return),
            "sp500_return_20d_pct": _round_optional(spx_return),
            "relative_return_20d_pct": _round_optional(relative),
        },
    )


def _equal_weight_breadth_signal() -> MarketBreadthSignal:
    start_date = date.today() - timedelta(days=620)
    series = market_repository.load_cached_ohlcv_for_tickers(EQUAL_WEIGHT_MARKET_TICKERS, start_date=start_date)
    status = compute_equal_weight_breadth_status(series, tickers=EQUAL_WEIGHT_MARKET_TICKERS)
    ticker_metrics = {}
    details: list[str] = []
    for ticker in EQUAL_WEIGHT_MARKET_TICKERS:
        rows = series.get(ticker, [])
        day_pct = _period_return_pct(rows, days=1)
        return_20d = _period_return_pct(rows, days=20)
        ticker_status = next((item for item in status.ticker_status if item.ticker == ticker), None)
        ticker_metrics[ticker] = {
            "day_pct": _round_optional(day_pct),
            "return_20d_pct": _round_optional(return_20d),
            "distance_from_high_pct": ticker_status.distance_from_high_pct if ticker_status else None,
            "drawdown_from_high_pct": ticker_status.drawdown_from_high_pct if ticker_status else None,
        }
        details.append(f"{ticker} Tag {_format_optional_pct(day_pct)}")
    return MarketBreadthSignal(
        key="equal_weight_etfs",
        title="Gleichgewichtete ETFs",
        value=_breadth_mode_label(status.mode),
        detail=" · ".join(details) if details else status.message,
        tone=_tone_for_breadth_mode(status.mode),
        comment=status.message,
        metrics={
            "mode": status.mode,
            "candidate_mode": status.candidate_mode,
            "rule": status.rule,
            "worst_drawdown_pct": status.worst_drawdown_pct,
            "confirmation_days": status.confirmation_days,
            "candidate_streak": status.candidate_streak,
            "tickers": ticker_metrics,
        },
    )


def _advance_decline_line_signal(
    latest: MarketBreadthOverviewPoint,
    *,
    index_ticker: str,
    index_at_high: bool,
    ad_at_high: bool,
    detail: str,
) -> MarketBreadthSignal:
    index_name = MARKET_AMPEL_INDEXES.get(_normalize_ampel_ticker(index_ticker), index_ticker)
    divergence = bool(index_at_high and not ad_at_high)
    return MarketBreadthSignal(
        key="advance_decline_line",
        title=f"Advance/Decline Linie vs. {index_name}",
        value=_format_number(latest.ad_line, digits=0),
        detail=detail,
        tone="warning" if divergence else "good",
        comment=(
            f"Divergenz liegt vor, wenn {index_name} nahe am 20T-Hoch steht, "
            "die A/D-Linie dieses Hoch aber nicht bestätigt."
        ),
        metrics={
            "ad_line": latest.ad_line,
            "index_ticker": _normalize_ampel_ticker(index_ticker),
            "index_at_20d_high": index_at_high,
            "ad_line_at_20d_high": ad_at_high,
            "divergence": divergence,
        },
    )


def _advance_decline_ratio_signal(latest: MarketBreadthOverviewPoint) -> MarketBreadthSignal:
    ratio = latest.advance_decline_ratio
    if ratio is None:
        tone = "neutral"
        comment = "Keine Advancer/Decliner-Basis verfügbar."
    elif ratio > 1:
        tone = "good"
        comment = "Mehr steigende als fallende Aktien: positive Tagesbreite."
    elif ratio < 1:
        tone = "bad"
        comment = "Mehr fallende als steigende Aktien: negative Tagesbreite."
    else:
        tone = "neutral"
        comment = "Advancer und Decliner sind ausgeglichen."
    return MarketBreadthSignal(
        key="advance_decline_ratio",
        title="Advance/Decline Ratio",
        value=_format_number(ratio, digits=2),
        detail=f"{latest.advancers} Advancer / {latest.decliners} Decliner",
        tone=tone,
        comment=comment,
        metrics={"advancers": latest.advancers, "decliners": latest.decliners, "ratio": ratio},
    )


def _up_down_volume_signal(latest: MarketBreadthOverviewPoint) -> MarketBreadthSignal:
    ratio = latest.up_down_volume_ratio
    if ratio is None:
        tone = "neutral"
        comment = "Up/Down-Volume ist nach dem nächsten Breadth-Refresh verfügbar."
    elif ratio > 1:
        tone = "good"
        comment = "Mehr Volumen in steigenden als in fallenden Aktien: konstruktive Volumenbreite."
    elif ratio < 1:
        tone = "bad"
        comment = "Mehr Volumen in fallenden als in steigenden Aktien: negative Volumenbreite."
    else:
        tone = "neutral"
        comment = "Up- und Down-Volume sind ausgeglichen."
    return MarketBreadthSignal(
        key="up_down_volume",
        title="Up/Down Volume",
        value=_format_number(ratio, digits=2),
        detail=f"Up {_format_compact_number(latest.up_volume)} / Down {_format_compact_number(latest.down_volume)}",
        tone=tone,
        comment=comment,
        metrics={"up_volume": latest.up_volume, "down_volume": latest.down_volume, "ratio": ratio},
    )


def _mcclellan_signal(latest: MarketBreadthOverviewPoint) -> MarketBreadthSignal:
    return MarketBreadthSignal(
        key="mcclellan",
        title="McClellan Oscillator",
        value=_format_number(latest.mcclellan, digits=1),
        detail=_mcclellan_label(latest.mcclellan),
        tone=_tone_for_mcclellan(latest.mcclellan),
        comment="A/D-Momentum aus ratio-adjusted net advances; über 0 ist konstruktiv.",
        metrics={"mcclellan": latest.mcclellan},
    )


def _new_high_low_signal(latest: MarketBreadthOverviewPoint) -> MarketBreadthSignal:
    label, tone = _nh_nl_ratio_label_and_tone(latest.nh_nl_ratio)
    return MarketBreadthSignal(
        key="new_highs_new_lows",
        title="Neue Hochs / Neue Tiefs",
        value=_format_number(latest.nh_nl_ratio, digits=2),
        detail=f"{latest.new_highs} neue Hochs / {latest.new_lows} neue Tiefs · {label}",
        tone=tone,
        comment="NH/NL Ratio = neue Hochs geteilt durch neue Tiefs.",
        metrics={"new_highs": latest.new_highs, "new_lows": latest.new_lows, "ratio": latest.nh_nl_ratio},
    )


def _moving_average_participation_signal(latest: MarketBreadthOverviewPoint, metadata: Mapping) -> MarketBreadthSignal:
    pct_50 = latest.pct_above_50sma
    pct_200 = latest.pct_above_200sma
    tone = _tone_for_deep_pct(pct_50, good=70, warning=30)
    return MarketBreadthSignal(
        key="moving_average_participation",
        title="Aktien über gleitenden Durchschnitten",
        value=f"50-SMA {_format_optional_pct(pct_50)}",
        detail=(
            f"20-SMA {_format_optional_pct(latest.pct_above_20sma)} · "
            f"50-SMA {_format_optional_pct(pct_50)} · 200-SMA {_format_optional_pct(pct_200)}"
        ),
        tone=tone,
        comment="Misst, wie breit der Markt über kurz-, mittel- und langfristigen Durchschnitten getragen wird.",
        metrics={
            "pct_above_20sma": latest.pct_above_20sma,
            "pct_above_50sma": pct_50,
            "pct_above_200sma": pct_200,
            "valid_for_50sma": _metadata_int(metadata, "valid_for_50sma"),
            "valid_for_200sma": _metadata_int(metadata, "valid_for_200sma"),
        },
    )


def _deemer_signal(latest: MarketBreadthOverviewPoint) -> MarketBreadthSignal:
    return MarketBreadthSignal(
        key="deemer_ratio",
        title="Deemer Ratio",
        value=_format_number(latest.deemer_ratio, digits=2),
        detail=_deemer_label(latest.deemer_ratio),
        tone=_tone_for_deemer(latest.deemer_ratio),
        comment="10-Tage-Summe Advancer geteilt durch 10-Tage-Summe Decliner; 1,97 markiert Breakaway-Momentum.",
        metrics={"deemer_ratio": latest.deemer_ratio},
    )


def _missing_market_deep_analysis(
    universe: str,
    *,
    message: str = "Keine ausreichenden Breadth-Daten im Cache. Starte refresh_prices und danach refresh_breadth.",
    coverage_ratio: float = 0.0,
    loaded_universe: int = 0,
    requested_universe: int | None = None,
    daily_covered_count: int = 0,
    valid_for_50sma: int = 0,
    valid_for_200sma: int = 0,
    nhnl_uses_intraday: bool = False,
) -> MarketDeepAnalysisResponse:
    return MarketDeepAnalysisResponse(
        as_of=date.today().isoformat(),
        source="missing",
        data_status="missing",
        message=message,
        universe=universe,
        coverage_ratio=coverage_ratio,
        loaded_universe=loaded_universe,
        requested_universe=requested_universe,
        daily_covered_count=daily_covered_count,
        valid_for_50sma=valid_for_50sma,
        valid_for_200sma=valid_for_200sma,
        nhnl_uses_intraday=nhnl_uses_intraday,
        metrics=[],
        checks=[],
        points=[],
    )


def get_volatility(*, limit: int = 180) -> VolatilityResponse:
    try:
        points = _cached_volatility_points(limit=limit)
    except MarketRepositoryUnavailable:
        points = []
    summary = summarize_volatility_points(points)
    source = "database" if points else "missing"
    return VolatilityResponse(
        as_of=points[-1].date if points else date.today().isoformat(),
        source=source,
        regime=str(summary.get("regime") or "Nicht berechnet"),
        status_cards=[VolatilityStatusCard.model_validate(item) for item in summary.get("status_cards", [])],
        points=[VolatilityPoint.model_validate(asdict(point)) for point in points],
    )


def get_sector_ranking(*, mode: str = "daily", periods: int = 15) -> SectorRankingResponse:
    clean_mode = "weekly" if mode == "weekly" else "daily"
    lookback_days = 210 if clean_mode == "weekly" else 90
    start_date = date.today() - timedelta(days=lookback_days)
    try:
        series = market_repository.load_cached_prices(SECTOR_ETF_TICKERS, start_date=start_date)
    except MarketRepositoryUnavailable:
        series = {}

    rows, history = compute_sector_ranking(
        series,
        mode=clean_mode,
        periods=periods,
    )
    if not rows:
        return SectorRankingResponse(
            as_of=date.today().isoformat(),
            source="missing",
            data_status="missing",
            mode=clean_mode,
            message="Keine Sektor-ETF-Preise im Cache. Starte refresh_prices mit Preset sector oder all.",
            rows=[],
            top=[],
            bottom=[],
            history=[],
        )

    as_of = max(point.date for points in series.values() for point in points).isoformat()
    status = _data_status_for_date(date.fromisoformat(as_of))
    return SectorRankingResponse(
        as_of=as_of,
        source="database",
        data_status=status,
        mode=clean_mode,
        message=f"Sektor-Ranking aus gecachten SPDR-Sektor-ETFs; Modus {clean_mode}.",
        rows=rows,
        top=rows[:3],
        bottom=list(reversed(rows[-3:])),
        history=history,
    )


def get_market_diagnostics(*, ticker: str = MARKET_TREND_BENCHMARK) -> MarketDiagnosticsResponse:
    clean_ticker = _normalize_ampel_ticker(ticker)
    overview = get_market_overview(ticker=clean_ticker)
    breadth = get_breadth()
    component_errors = []
    volatility = _optional_market_component("Volatilität", get_volatility, _empty_volatility(), component_errors)
    intermarket = _optional_market_component("Intermarket", _cached_intermarket_divergence, [], component_errors)
    rotation_groups, defensive_lead, defensive_spread = _optional_market_component(
        "Sektorrotation", _cached_sector_rotation, ([], None, None), component_errors)
    if volatility.source == "missing":
        component_errors.append("Volatilität: keine Daten")
    if not intermarket:
        component_errors.append("Intermarket: keine Daten")
    if not rotation_groups:
        component_errors.append("Sektorrotation: keine Daten")
    benchmark_drawdown_pct = _cached_benchmark_drawdown_pct(clean_ticker)

    checklist = _build_market_diagnostic_checks(
        overview=overview,
        breadth=breadth,
        volatility=volatility,
        intermarket=intermarket,
        defensive_lead=defensive_lead,
        defensive_spread_pct=defensive_spread,
        benchmark_drawdown_pct=benchmark_drawdown_pct,
    )
    warning_count = sum(1 for item in checklist if not item.passed and item.tone in {"warning", "bad"})
    source = _diagnostics_source(overview, intermarket, rotation_groups)
    data_status = ("partial" if component_errors else overview.data_status) if source != "missing" else "missing"

    return MarketDiagnosticsResponse(
        as_of=overview.as_of,
        source=source,
        data_status=data_status,
        component_errors=component_errors,
        message=_market_diagnostics_message(source, overview, breadth, intermarket, rotation_groups),
        summary=_market_diagnostics_summary(warning_count, defensive_lead, intermarket),
        warning_count=warning_count,
        defensive_lead=defensive_lead,
        defensive_spread_pct=defensive_spread,
        checklist=checklist,
        intermarket=intermarket,
        sector_rotation=rotation_groups,
    )


def refresh_market_breadth(
    *,
    tickers: list[str] | None = None,
    universe: str = DEFAULT_MARKET_UNIVERSE_KEY,
    lookback_days: int = 370,
    require_current_session: bool = True,
    job_id: str = "",
) -> dict:
    clean_tickers = _normalize_tickers(tickers or DEFAULT_MARKET_UNIVERSE_TICKERS)
    from app.repositories.universes import list_universe_tickers
    from dataclasses import replace
    official = set(list_universe_tickers(DEFAULT_MARKET_UNIVERSE_KEY, limit=None))
    if (universe != DEFAULT_MARKET_UNIVERSE_KEY or len(official) < 350
            or set(clean_tickers) != official):
        return dict(ok=False, skipped=True, partial=True, records_written=0,
                    reason="Nur das vollständige gespeicherte US-Universum darf Marktbreite veröffentlichen.")
    require_current_session = True
    start_date = date.today() - timedelta(days=max(550, min(2000, lookback_days)))
    observed_at = datetime.now(UTC)
    series = market_repository.load_cached_ohlcv_for_tickers(clean_tickers, start_date=start_date)
    session = expected_us_market_session(observed_at) if require_current_session else None
    session_metadata = {}
    if session is not None:
        from app.services.freshness import MIN_BREADTH_COVERAGE, required_quote_fetch

        fetch_boundary = required_quote_fetch(session, now=observed_at)
        series = {
            ticker: [
                bar for bar in bars
                if bar.date < session.date or (
                    bar.date == session.date and bar.fetched_at is not None
                    and fetch_boundary <= bar.fetched_at <= observed_at
                )
            ]
            for ticker, bars in series.items()
        }
        quote_times = sorted((bars[-1].fetched_at for bars in series.values()
                              if len(bars) >= 2 and bars[-1].date == session.date), reverse=True)
        covered = len(quote_times)
        required = ceil(len(clean_tickers) * MIN_BREADTH_COVERAGE)
        if not required or covered < required:
            return {
                "ok": False,
                "skipped": True,
                "coverage_gap": required - covered,
                "retry_candidates": [ticker for ticker, bars in series.items()
                                     if bars and bars[-1].date < session.date],
                "reason": f"Marktbreite wartet auf weitere aktuelle Kurse ({covered}/{len(clean_tickers)} Aktien).",
            }
        session_metadata = {"session_phase": session.phase, "observed_at": observed_at.isoformat(),
                            "quote_cutoff": quote_times[required - 1].isoformat()}
    computed = compute_breadth_series(series, universe=universe, universe_size=len(clean_tickers))
    if not computed:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Keine ausreichenden Price-Bars im Cache. Zuerst refresh_prices ausführen.",
            "universe": universe,
            "universe_size": len(clean_tickers),
            "covered_tickers": len(series),
        }

    if computed[-1].date != session.date or computed[-1].coverage_ratio < MIN_BREADTH_COVERAGE:
        return dict(ok=False, skipped=True, partial=True, reason="Sitzung oder Abdeckung unvollständig.")
    # Keep the warm-up history private and carry the published cumulative baseline forward.
    prior = market_repository.list_breadth_daily(universe, limit=3)
    anchor = next((p for p in reversed(prior) if p.date < session.date), None)
    if anchor:
        offset = next((p.ad_line for p in computed if p.date == anchor.date), None)
        if offset is None:
            return dict(ok=False, skipped=True, partial=True, reason="Anschluss an die Marktbreitenhistorie fehlt.")
        computed = [replace(p, ad_line=p.ad_line - offset + anchor.ad_line) for p in computed if p.date > anchor.date]
    else:
        computed = computed[252:] or computed[-1:]
    writes = [
        BreadthDailyWrite(
            universe=point.universe,
            date=point.date,
            advancers=point.advancers,
            decliners=point.decliners,
            ad_line=point.ad_line,
            mcclellan=point.mcclellan,
            pct_above_20sma=point.pct_above_20sma,
            pct_above_50sma=point.pct_above_50sma,
            pct_above_200sma=point.pct_above_200sma,
            new_highs=point.new_highs,
            new_lows=point.new_lows,
            metadata_json={
                "coverage_ratio": point.coverage_ratio,
                "universe_size": point.universe_size,
                "loaded_universe": point.loaded_universe,
                "covered_count": point.covered_count,
                "daily_covered_count": point.covered_count,
                "valid_for_50sma": point.valid_for_50sma,
                "valid_for_200sma": point.valid_for_200sma,
                "nhnl_uses_intraday": True,
                "valid_for_nhnl": point.valid_for_nhnl,
                **(session_metadata if session and point.date == session.date else {}),
                "up_volume": point.up_volume,
                "down_volume": point.down_volume,
                "up_down_volume_ratio": point.up_down_volume_ratio,
            },
        )
        for point in computed
    ]
    volatility_points = _cached_volatility_points(limit=180)
    volatility_summary = summarize_volatility_points(volatility_points)
    equal_weight_breadth = _cached_equal_weight_breadth_status(lookback_days=lookback_days)
    margin_debt_summary = _latest_margin_debt_summary()
    trend_point = _latest_cached_trend_ampel_point(MARKET_TREND_BENCHMARK, lookback_days=lookback_days)
    snapshot = build_market_snapshot(
        computed[-1],
        volatility_summary=volatility_summary,
        equal_weight_breadth_summary=equal_weight_breadth.to_dict(),
        margin_debt_summary=margin_debt_summary,
        trend_point=trend_point,
        trend_ticker=MARKET_TREND_BENCHMARK,
    )
    rows_written = market_repository.upsert_breadth_daily(writes, snapshot=snapshot, job_id=job_id)
    return {
        "ok": True,
        "universe": universe,
        "universe_size": len(clean_tickers),
        "covered_tickers": len(series),
        "loaded_universe": len(series),
        "records_seen": sum(len(points) for points in series.values()),
        "records_written": rows_written + 1,
        "breadth_rows_written": rows_written,
        "snapshot_date": computed[-1].date.isoformat(),
        "coverage_ratio": computed[-1].coverage_ratio,
        "phase": snapshot.ampel_phase,
        "trend_phase": trend_point.phase if trend_point else None,
        "equal_weight_breadth": equal_weight_breadth.to_dict(),
        "volatility_regime": snapshot.volatility_regime,
        "margin_debt": margin_debt_summary,
    }


def compute_breadth_series(
    series: Mapping[str, list[MarketPricePoint | MarketOhlcvPoint]],
    *,
    universe: str,
    universe_size: int | None = None,
) -> list[BreadthComputationPoint]:
    clean_series = {
        ticker: sorted(points, key=lambda point: point.date)
        for ticker, points in series.items()
        if len(points) >= 2
    }
    loaded_universe = len(clean_series)
    total_universe_size = universe_size or loaded_universe
    if not clean_series or total_universe_size <= 0:
        return []

    histories: dict[str, list[MarketPricePoint | MarketOhlcvPoint]] = {ticker: [] for ticker in clean_series}
    by_date: dict[date, dict[str, MarketPricePoint | MarketOhlcvPoint]] = {}
    for ticker, points in clean_series.items():
        for point in points:
            by_date.setdefault(point.date, {})[ticker] = point

    ad_line = 0.0
    ema_19: float | None = None
    ema_39: float | None = None
    computed: list[BreadthComputationPoint] = []
    dates = sorted(by_date)
    nh_window = 252
    # Keep closing-price indicators independent of gaps in the daily range.
    last_incomplete: dict[str, int] = {}
    # Monotone queues track extremes of the prior 252 sessions in amortized O(1).
    highs = {ticker: deque() for ticker in clean_series}
    lows = {ticker: deque() for ticker in clean_series}

    for current_date in dates:
        todays_points = by_date[current_date]
        advancers = 0
        decliners = 0
        above_20 = 0
        above_50 = 0
        above_200 = 0
        eligible_20 = 0
        eligible_50 = 0
        eligible_200 = 0
        eligible_nhnl = 0
        new_highs = 0
        new_lows = 0
        up_volume = 0.0
        down_volume = 0.0

        for ticker, point in todays_points.items():
            history = histories[ticker]
            if history:
                previous_close = history[-1].close
                point_volume = _point_volume(point)
                if point.close > previous_close:
                    advancers += 1
                    up_volume += point_volume
                elif point.close < previous_close:
                    decliners += 1
                    down_volume += point_volume

            history_size = len(history)
            if history_size >= 19:
                eligible_20 += 1
                above_20 += int(point.close > sum(chain((item.close for item in history[-19:]), (point.close,))) / 20)
            if history_size >= 49:
                eligible_50 += 1
                above_50 += int(point.close > sum(chain((item.close for item in history[-49:]), (point.close,))) / 50)
            if history_size >= 199:
                eligible_200 += 1
                above_200 += int(point.close > sum(chain((item.close for item in history[-199:]), (point.close,))) / 200)

            hi, lo = highs[ticker], lows[ticker]
            if not getattr(point, "ohlc_complete", False):
                last_incomplete[ticker] = history_size
                hi.clear()
                lo.clear()
            else:
                boundary = history_size - nh_window
                while hi and hi[0][0] < boundary:
                    hi.popleft()
                while lo and lo[0][0] < boundary:
                    lo.popleft()
                h, low = _point_high(point), _point_low(point)
                if boundary >= 0 and last_incomplete.get(ticker, -1) < boundary:
                    eligible_nhnl += 1
                    new_highs += int(h > hi[0][1])
                    new_lows += int(low < lo[0][1])
                while hi and h >= hi[-1][1]:
                    hi.pop()
                while lo and low <= lo[-1][1]:
                    lo.pop()
                hi.append((history_size, h))
                lo.append((history_size, low))
            history.append(point)

        net_advances = advancers - decliners
        ad_line += net_advances
        breadth_base = advancers + decliners
        if breadth_base > 0:
            rana = (net_advances / breadth_base) * 1000.0
            ema_19 = _ema(rana, previous=ema_19, period=19)
            ema_39 = _ema(rana, previous=ema_39, period=39)
        mcclellan = (ema_19 - ema_39) if ema_19 is not None and ema_39 is not None else 0.0
        covered_count = len(todays_points)
        up_down_volume_ratio = up_volume / down_volume if down_volume > 0 else None

        computed.append(
            BreadthComputationPoint(
                universe=universe,
                date=current_date,
                advancers=advancers,
                decliners=decliners,
                ad_line=ad_line,
                mcclellan=mcclellan,
                pct_above_20sma=_pct(above_20, eligible_20),
                pct_above_50sma=_pct(above_50, eligible_50),
                pct_above_200sma=_pct(above_200, eligible_200),
                new_highs=new_highs,
                new_lows=new_lows,
                coverage_ratio=covered_count / total_universe_size,
                universe_size=total_universe_size,
                loaded_universe=loaded_universe,
                covered_count=covered_count,
                valid_for_50sma=eligible_50,
                valid_for_200sma=eligible_200,
                valid_for_nhnl=eligible_nhnl,
                up_volume=up_volume if up_volume > 0 else None,
                down_volume=down_volume if down_volume > 0 else None,
                up_down_volume_ratio=up_down_volume_ratio,
            )
        )

    return computed


def compute_sector_ranking(
    series: Mapping[str, list[MarketPricePoint]],
    *,
    mode: str = "daily",
    periods: int = 15,
) -> tuple[list[SectorRankingRow], list[SectorRankingPoint]]:
    close_by_ticker = {
        ticker: {point.date: point.close for point in sorted(points, key=lambda item: item.date)}
        for ticker, points in series.items()
        if ticker in SECTOR_ETFS and len(points) >= 2
    }
    if not close_by_ticker:
        return [], []

    all_dates = sorted({item_date for closes in close_by_ticker.values() for item_date in closes})
    if len(all_dates) < 2:
        return [], []

    aligned: dict[str, list[float | None]] = {}
    for ticker, closes in close_by_ticker.items():
        previous: float | None = None
        values: list[float | None] = []
        for current_date in all_dates:
            if current_date in closes:
                previous = closes[current_date]
            values.append(previous)
        if sum(value is not None for value in values) >= 2:
            aligned[ticker] = values

    period_returns: list[tuple[date, dict[str, float]]] = []
    step = 5 if mode == "weekly" else 1
    for index in range(step, len(all_dates)):
        current_returns: dict[str, float] = {}
        for ticker, values in aligned.items():
            current = values[index]
            previous = values[index - step]
            if current is None or previous is None or previous <= 0:
                continue
            current_returns[ticker] = (current / previous - 1) * 100
        if current_returns:
            period_returns.append((all_dates[index], current_returns))

    if not period_returns:
        return [], []

    latest_date, latest_returns = period_returns[-1]
    rows = [
        SectorRankingRow(
            ticker=ticker,
            name=SECTOR_ETFS[ticker],
            rank=rank,
            return_pct=return_pct,
            return_1d_pct=_trailing_return(aligned[ticker], 1),
            return_5d_pct=_trailing_return(aligned[ticker], 5),
            return_20d_pct=_trailing_return(aligned[ticker], 20),
        )
        for rank, (ticker, return_pct) in enumerate(
            sorted(latest_returns.items(), key=lambda item: item[1], reverse=True),
            start=1,
        )
    ]

    history: list[SectorRankingPoint] = []
    for current_date, returns in period_returns[-max(1, min(60, periods)) :]:
        for rank, (ticker, return_pct) in enumerate(
            sorted(returns.items(), key=lambda item: item[1], reverse=True),
            start=1,
        ):
            history.append(
                SectorRankingPoint(
                    date=current_date.isoformat(),
                    ticker=ticker,
                    name=SECTOR_ETFS.get(ticker, ticker),
                    rank=rank,
                    return_pct=return_pct,
                )
            )

    return rows, history


def compute_intermarket_divergence(
    series: Mapping[str, list[MarketOhlcvPoint]],
) -> list[MarketIntermarketItem]:
    results: list[MarketIntermarketItem] = []
    for ticker, name in INTERMARKET_INDEXES.items():
        points = sorted(series.get(ticker, []), key=lambda point: point.date)
        if len(points) < 5:
            continue
        latest = points[-1]
        previous = points[-2]
        day_pct = _safe_pct_change(latest.close, previous.close)
        previous_highs = [point.high for point in points[:-1]][-20:]
        valid_previous_highs = [value for value in previous_highs if value is not None]
        reference_high = max(valid_previous_highs) if len(valid_previous_highs) >= 10 else None
        dist_to_high = _safe_pct_change(latest.close, reference_high)
        at_20d_high = bool(reference_high and latest.close >= reference_high * 0.998)
        tone = _tone_for_intermarket(at_20d_high, dist_to_high)
        results.append(
            MarketIntermarketItem(
                ticker=ticker,
                name=name,
                close=round(latest.close, 2),
                day_pct=_round_optional(day_pct),
                dist_to_20d_high_pct=_round_optional(dist_to_high),
                at_20d_high=at_20d_high,
                tone=tone,
                status=_intermarket_status(at_20d_high, dist_to_high),
            )
        )
    return results


def compute_sector_rotation(
    series: Mapping[str, list[MarketPricePoint]],
    *,
    lookback_days: int = 10,
) -> tuple[list[MarketSectorRotationGroup], bool | None, float | None]:
    defensive_items = _sector_rotation_items(series, DEFENSIVE_SECTOR_TICKERS, "defensive", lookback_days)
    offensive_items = _sector_rotation_items(series, OFFENSIVE_SECTOR_TICKERS, "offensive", lookback_days)
    defensive_avg = _avg_optional([item.return_10d_pct for item in defensive_items])
    offensive_avg = _avg_optional([item.return_10d_pct for item in offensive_items])
    defensive_lead = None
    spread = None
    if defensive_avg is not None and offensive_avg is not None:
        spread = round(defensive_avg - offensive_avg, 2)
        defensive_lead = defensive_avg > offensive_avg

    return (
        [
            MarketSectorRotationGroup(
                group="defensive",
                label="Defensiv",
                avg_return_10d_pct=_round_optional(defensive_avg),
                items=defensive_items,
            ),
            MarketSectorRotationGroup(
                group="offensive",
                label="Offensiv",
                avg_return_10d_pct=_round_optional(offensive_avg),
                items=offensive_items,
            ),
        ],
        defensive_lead,
        spread,
    )


def build_market_snapshot(
    point: BreadthComputationPoint,
    volatility_summary: dict | None = None,
    *,
    equal_weight_breadth_summary: dict | None = None,
    margin_debt_summary: dict | None = None,
    trend_point: TrendAmpelPoint | None = None,
    trend_ticker: str = MARKET_TREND_BENCHMARK,
) -> MarketSnapshotWrite:
    volatility_regime = str((volatility_summary or {}).get("regime") or "Nicht berechnet")
    regime = classify_market_regime(
        MarketRegimeInput(
            pct_above_20sma=point.pct_above_20sma,
            pct_above_50sma=point.pct_above_50sma,
            pct_above_200sma=point.pct_above_200sma,
            mcclellan=point.mcclellan,
            advancers=point.advancers,
            decliners=point.decliners,
            new_highs=point.new_highs,
            new_lows=point.new_lows,
            coverage_ratio=point.coverage_ratio,
            universe_size=point.universe_size,
            covered_count=point.loaded_universe,
            volatility_regime=volatility_regime,
            volatility_summary=volatility_summary or {},
            margin_debt_summary=margin_debt_summary or {},
        )
    )
    trend_ampel = _trend_ampel_metrics(trend_point, ticker=trend_ticker)
    equal_weight_breadth = _normalize_equal_weight_breadth_summary(equal_weight_breadth_summary)
    equal_weight_mode = _normalize_breadth_mode(str(equal_weight_breadth.get("mode") or "wachsam"))
    kpis = [*regime.kpis, _equal_weight_breadth_kpi(equal_weight_breadth)]
    metrics = {
        **regime.metrics,
        "kpis": kpis,
        "breadth_phase": regime.phase,
        "equal_weight_breadth": equal_weight_breadth,
        "trend_ampel": trend_ampel,
        "market_ampel_logic": trend_point.logic if trend_point else None,
        "market_ampel_ruleset": AMPEL_RULESET_VERSION if trend_point else None,
        "daily_covered_count": point.covered_count,
        "valid_for_50sma": point.valid_for_50sma,
        "valid_for_200sma": point.valid_for_200sma,
    }
    if trend_point is not None:
        metrics["action"] = _combined_market_action(
            trend_phase=trend_point.phase,
            breadth_action=regime.action,
            breadth_mode=equal_weight_mode,
            volatility_regime=volatility_regime,
            warning_count=regime.warning_count,
            powertrend_state=trend_point.powertrend_state if trend_point.logic == "ibd" else "off",
        )

    return MarketSnapshotWrite(
        date=point.date,
        ampel_phase=trend_point.phase if trend_point is not None else regime.phase,
        warning_count=regime.warning_count,
        breadth_mode=equal_weight_mode,
        volatility_regime=volatility_regime,
        metrics_json=metrics,
    )


def _cached_trend_ampel_points(
    ticker: str, *, lookback_days: int, logic: MarketAmpelLogic | None = None,
) -> tuple[TrendAmpelPoint, ...]:
    start_date = date(1900, 1, 1)
    bars, _used_ticker = _load_cached_index_ohlcv(ticker, start_date=start_date)
    if len(bars) < 2:
        return ()
    points = _cached_ampel_calculation(
        tuple(_trend_bar_from_ohlcv(p) for p in _confirmed_ampel_bars(bars)),
        ticker,
        logic or _selected_market_ampel_logic(),
    )
    return points


def _latest_cached_trend_ampel_point(ticker: str, *, lookback_days: int, logic: MarketAmpelLogic | None = None) -> TrendAmpelPoint | None:
    points = _cached_trend_ampel_points(ticker, lookback_days=lookback_days, logic=logic)
    return points[-1] if points else None


def _market_trend_ampel_for_ticker(
    ticker: str, *, lookback_days: int, logic: MarketAmpelLogic | None = None,
) -> MarketTrendAmpel | None:
    clean_ticker = _normalize_ampel_ticker(ticker)
    points = _cached_trend_ampel_points(clean_ticker, lookback_days=lookback_days, logic=logic)
    return _trend_ampel_from_points(points, ticker=clean_ticker) if points else None


def _trend_ampel_from_points(points: Sequence[TrendAmpelPoint], *, ticker: str) -> MarketTrendAmpel:
    raw = _trend_ampel_metrics(points[-1], ticker=ticker)
    last_changed_at, last_change_reason = _last_phase_change(points)
    raw.update(
        last_changed_at=last_changed_at,
        last_change_reason=last_change_reason,
        last_cycle_event=_last_cycle_event(points),
    )
    if raw.get("logic") == "ibd":
        raw["phase_label"] = _ibd_phase_info(points[-1], points).label
    if len(points) > 1 and points[-1].price_data_complete and points[-2].price_data_complete:
        previous = points[-2]
        if previous.date == previous_us_market_session_date(date.fromisoformat(raw["as_of"])).isoformat():
            raw.update(previous_phase=previous.phase, previous_phase_as_of=previous.date)
    if "logic" not in raw:
        raw = {**raw, "logic": getattr(points[-1], "logic", None) or "current"}
    return MarketTrendAmpel.model_validate(raw)


def _cached_volatility_points(*, limit: int = 180):
    start_date = date.today() - timedelta(days=900)
    series = market_repository.load_cached_prices(VOLATILITY_TICKERS, start_date=start_date)
    return compute_volatility_dashboard(series, limit=limit)


def _cached_equal_weight_breadth_status(*, lookback_days: int = 520) -> EqualWeightBreadthStatus:
    start_date = date.today() - timedelta(days=max(420, min(1200, lookback_days + 420)))
    series = market_repository.load_cached_ohlcv_for_tickers(EQUAL_WEIGHT_MARKET_TICKERS, start_date=start_date)
    return compute_equal_weight_breadth_status(series, tickers=EQUAL_WEIGHT_MARKET_TICKERS)


def _normalize_equal_weight_breadth_summary(summary: dict | None) -> dict:
    if not isinstance(summary, dict) or not summary:
        return missing_equal_weight_breadth_status(
            "Equal-Weight-Breite nicht berechnet. RSP/QQEW über Smart Refresh laden.",
            tickers=EQUAL_WEIGHT_MARKET_TICKERS,
        ).to_dict()
    mode = _normalize_breadth_mode(str(summary.get("mode") or "wachsam"))
    candidate_mode = _normalize_breadth_mode(str(summary.get("candidate_mode") or mode))
    normalized = dict(summary)
    normalized["mode"] = mode
    normalized["candidate_mode"] = candidate_mode
    normalized.setdefault("tickers", EQUAL_WEIGHT_MARKET_TICKERS)
    normalized.setdefault("confirmation_days", 3)
    normalized.setdefault(
        "rule",
        "Status nur für Marktbreite Gleichgewichtete Indizes (RSP, QQEW): "
        "Rückenwind <= 4% unter 52W-Hoch, Wachsam > 4% bis 8%, Schutz > 8%; "
        "Aktivierung nach 3 bestätigten Handelstagen.",
    )
    return normalized


def _equal_weight_breadth_kpi(summary: dict) -> dict:
    mode = _normalize_breadth_mode(str(summary.get("mode") or "wachsam"))
    worst_drawdown = _coerce_float(summary.get("worst_drawdown_pct"))
    confirmation_days = int(summary.get("confirmation_days") or 3)
    streak = int(summary.get("candidate_streak") or 0)
    source = str(summary.get("source") or "missing")
    if worst_drawdown is None:
        detail = "RSP/QQEW 52W-Abstand fehlt; Smart Refresh/Price Cache prüfen"
    else:
        detail = (
            f"RSP/QQEW: schlechtester Abstand {worst_drawdown:.1f}% unter 52W-Hoch; "
            f"{streak}/{confirmation_days} Handelstage"
        )
    if source in {"missing", "insufficient"}:
        detail = f"{detail} · {source}"
    return {
        "label": "Marktbreite EW-Indizes",
        "value": _breadth_mode_label(mode),
        "detail": detail,
        "tone": _tone_for_breadth_mode(mode),
    }


def _latest_margin_debt_summary() -> dict:
    try:
        return asdict(fetch_latest_margin_debt_snapshot())
    except FinraMarginDebtUnavailable:
        return {}


def _cached_intermarket_divergence() -> list[MarketIntermarketItem]:
    start_date = date.today() - timedelta(days=120)
    tickers = list(INTERMARKET_INDEXES)
    try:
        series = market_repository.load_cached_ohlcv_for_tickers(tickers, start_date=start_date)
    except MarketRepositoryUnavailable:
        series = {}
    for ticker in tickers:
        if ticker in series:
            continue
        rows, _used_ticker = _load_cached_index_ohlcv(ticker, start_date=start_date)
        series[ticker] = rows
    return compute_intermarket_divergence(series)


def _cached_sector_rotation() -> tuple[list[MarketSectorRotationGroup], bool | None, float | None]:
    start_date = date.today() - timedelta(days=70)
    tickers = [*DEFENSIVE_SECTOR_TICKERS, *OFFENSIVE_SECTOR_TICKERS]
    try:
        series = market_repository.load_cached_prices(tickers, start_date=start_date)
    except MarketRepositoryUnavailable:
        series = {}
    groups, defensive_lead, defensive_spread = compute_sector_rotation(series, lookback_days=10)
    if not any(item.return_10d_pct is not None for group in groups for item in group.items):
        return [], None, None
    return groups, defensive_lead, defensive_spread


def _cached_benchmark_drawdown_pct(ticker: str = MARKET_TREND_BENCHMARK) -> float | None:
    bars, _used_ticker = _load_cached_index_ohlcv(
        _normalize_ampel_ticker(ticker),
        start_date=date.today() - timedelta(days=420),
    )
    if not bars:
        return None
    closes = [point.close for point in bars if point.close > 0]
    if not closes:
        return None
    high = max(closes)
    if high <= 0:
        return None
    return (closes[-1] / high - 1) * 100


def _deep_analysis_points(rows: Sequence) -> list[MarketDeepAnalysisPoint]:
    points: list[MarketDeepAnalysisPoint] = []
    advancer_window: list[int] = []
    decliner_window: list[int] = []
    for row in rows:
        advancers = int(row.advancers or 0)
        decliners = int(row.decliners or 0)
        advancer_window.append(advancers)
        decliner_window.append(decliners)
        if len(advancer_window) > 10:
            advancer_window.pop(0)
            decliner_window.pop(0)
        deemer_ratio = None
        if len(advancer_window) >= 10 and sum(decliner_window) > 0:
            deemer_ratio = sum(advancer_window) / sum(decliner_window)
        nh_nl_ratio = _safe_ratio(int(row.new_highs or 0), int(row.new_lows or 0))
        points.append(
            MarketDeepAnalysisPoint(
                date=row.date.isoformat(),
                ad_line=float(row.ad_line) if row.ad_line is not None else None,
                mcclellan=float(row.mcclellan) if row.mcclellan is not None else None,
                new_highs=int(row.new_highs or 0),
                new_lows=int(row.new_lows or 0),
                nh_nl_ratio=nh_nl_ratio,
                pct_above_50sma=float(row.pct_above_50sma) if row.pct_above_50sma is not None else None,
                pct_above_200sma=float(row.pct_above_200sma) if row.pct_above_200sma is not None else None,
                deemer_ratio=deemer_ratio,
            )
        )
    return points


def _index_ad_confirmation(
    points: Sequence[MarketDeepAnalysisPoint],
    *,
    index_ticker: str = MARKET_TREND_BENCHMARK,
) -> tuple[bool, bool, str]:
    clean_ticker = _normalize_ampel_ticker(index_ticker)
    index_name = MARKET_AMPEL_INDEXES.get(clean_ticker, clean_ticker)
    bars, _used_ticker = _load_cached_index_ohlcv(
        clean_ticker,
        start_date=date.today() - timedelta(days=120),
    )
    if len(bars) < 21 or len(points) < 21:
        return False, False, f"{index_name}- oder A/D-Historie im Cache zu kurz."

    bars_by_date = {point.date.isoformat(): point for point in bars}
    breadth_by_date = {point.date: point for point in points if point.ad_line is not None}
    common_dates = sorted(set(bars_by_date) & set(breadth_by_date))
    if len(common_dates) < 21:
        return False, False, f"{index_name}- und A/D-Historie haben zu wenige gemeinsame Handelstage."

    latest_date = common_dates[-1]
    previous_dates = common_dates[-21:-1]
    latest_bar = bars_by_date[latest_date]
    latest_breadth = breadth_by_date[latest_date]
    latest_close = latest_bar.close
    previous_highs = [bars_by_date[current_date].high for current_date in previous_dates]
    previous_ad_values = [
        float(breadth_by_date[current_date].ad_line)
        for current_date in previous_dates
        if breadth_by_date[current_date].ad_line is not None
    ]
    latest_ad = latest_breadth.ad_line
    if latest_ad is None or len(previous_highs) < 10 or len(previous_ad_values) < 10:
        return False, False, "A/D-Linie oder 20T-Referenzhoch nicht verfügbar."

    reference_high = max(previous_highs)
    reference_ad_high = max(previous_ad_values)
    spx_at_high = latest_close >= reference_high * 0.998
    # A/D can be negative: a multiplicative price tolerance reverses its meaning.
    ad_at_high = latest_ad >= reference_ad_high
    if spx_at_high and ad_at_high:
        detail = f"{index_name} und A/D-Linie bestätigen sich."
    elif spx_at_high:
        detail = f"{index_name} nahe 20T-Hoch, A/D-Linie bestätigt nicht."
    else:
        detail = f"{index_name} nicht nahe 20T-Hoch; keine aktive Divergenz."
    return spx_at_high, ad_at_high, detail


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    if denominator > 0:
        return numerator / denominator
    return None


def _mcclellan_label(value: float | None) -> str:
    if value is None:
        return "Nicht verfügbar"
    if value > 125:
        return "Extrem aufwärts"
    if value > 80:
        return "Überdehnt aufwärts"
    if value > 50:
        return "Impuls aufwärts"
    if value > 0:
        return "Konstruktiv"
    if value > -50:
        return "Schwach"
    if value > -80:
        return "Impuls abwärts"
    if value > -125:
        return "Überdehnt abwärts"
    return "Extrem abwärts"


def _deemer_label(value: float | None) -> str:
    if value is None:
        return "Nicht verfügbar"
    if value >= 1.97:
        return "Sehr gut - Breakaway Momentum"
    if value >= 1.50:
        return "Gut - konstruktiv"
    if value >= 1.00:
        return "Neutral"
    return "Schlecht - schwache Breite"


def _tone_for_mcclellan(value: float | None) -> str:
    if value is None:
        return "neutral"
    if value > 0:
        return "good"
    if value > -50:
        return "warning"
    return "bad"


def _tone_for_ratio(value: float | None, *, good: float, warning: float) -> str:
    if value is None:
        return "neutral"
    if value > good:
        return "good"
    if value >= warning:
        return "warning"
    return "bad"


def _tone_for_deep_pct(value: float | None, *, good: float, warning: float) -> str:
    if value is None:
        return "neutral"
    if value >= good:
        return "good"
    if value >= warning:
        return "warning"
    return "bad"


def _tone_for_deemer(value: float | None) -> str:
    if value is None:
        return "neutral"
    if value >= 1.50:
        return "good"
    if value >= 1.0:
        return "warning"
    return "bad"


def _build_market_diagnostic_checks(
    *,
    overview: MarketOverviewResponse,
    breadth: BreadthResponse,
    volatility: VolatilityResponse,
    intermarket: list[MarketIntermarketItem],
    defensive_lead: bool | None,
    defensive_spread_pct: float | None,
    benchmark_drawdown_pct: float | None,
) -> list[MarketDiagnosticCheck]:
    trend = overview.trend_ampel
    trend_phase = trend.phase if trend else overview.phase
    stable = trend_phase != "rot" or bool(trend and trend.anchor_date)
    intermarket_divergence = _has_intermarket_divergence(intermarket)
    stress_regime = volatility.regime in STRESS_VOLATILITY_REGIMES
    if not stress_regime:
        stress_regime = any(card.title == "VIX Regime" and card.status == "Stress" for card in volatility.status_cards)

    return [
        _diagnostic_check(
            "data",
            "Price-Cache vorhanden",
            overview.source == "database" or breadth.source == "database",
            "Marktdiagnose nutzt gespeicherte Snapshots und Price-Bars; keine Liveberechnung im Request.",
        ),
        _diagnostic_check(
            "trend",
            "Kein substanzieller Drawdown (> -8%)",
            benchmark_drawdown_pct is None or benchmark_drawdown_pct > -8,
            f"Benchmark-Drawdown: {_format_optional_pct(benchmark_drawdown_pct)}",
        ),
        _diagnostic_check(
            "trend",
            "Stabilisierung?",
            stable,
            f"Phase: {overview.phase_label}"
            + (f" · Ankertag {trend.anchor_date}" if trend and trend.anchor_date else ""),
        ),
        _diagnostic_check(
            "trend",
            "Startschuss (>= Gelb)?",
            trend_phase in {"gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck"},
            f"Trend-Ampel: {_phase_label(trend_phase)}",
        ),
        _diagnostic_check(
            "breadth",
            "Marktbreite Gleichgewichtete Indizes?",
            overview.breadth_mode != "schutz",
            f"RSP/QQEW 3-Tage-Modus: {_breadth_mode_label(overview.breadth_mode)} · "
            f"Universe-Coverage {(breadth.coverage_ratio * 100):.0f}%",
        ),
        _diagnostic_check(
            "volatility",
            "VIX Regime nicht Stress?",
            not stress_regime,
            f"Regime: {volatility.regime}",
        ),
        _diagnostic_check(
            "warning",
            "Warnzeichen <=2?",
            overview.warning_count <= 2,
            f"{overview.warning_count} aktiv",
        ),
        _diagnostic_check(
            "intermarket",
            "Intermarket-Konvergenz",
            not intermarket_divergence,
            _intermarket_detail(intermarket),
        ),
        _diagnostic_check(
            "rotation",
            "Sektorrotation in Defensive" if defensive_lead else "Keine Sektorrotation in Defensive",
            defensive_lead is not True,
            "Spread: "
            + (_format_optional_pct(defensive_spread_pct) if defensive_spread_pct is not None else "n/a"),
        ),
    ]


def _diagnostic_check(category: str, label: str, passed: bool, detail: str) -> MarketDiagnosticCheck:
    return MarketDiagnosticCheck(
        category=category,
        label=label,
        passed=passed,
        detail=detail,
        tone="good" if passed else "warning",
    )


def _sector_rotation_items(
    series: Mapping[str, list[MarketPricePoint]],
    tickers: tuple[str, ...],
    group: str,
    lookback_days: int,
) -> list[MarketSectorRotationItem]:
    items: list[MarketSectorRotationItem] = []
    for ticker in tickers:
        points = sorted(series.get(ticker, []), key=lambda point: point.date)
        return_pct = None
        if len(points) > lookback_days:
            return_pct = _safe_pct_change(points[-1].close, points[-1 - lookback_days].close)
        items.append(
            MarketSectorRotationItem(
                ticker=ticker,
                name=SECTOR_ETFS.get(ticker, ticker),
                group=group,
                return_10d_pct=_round_optional(return_pct),
            )
        )
    return items


def _diagnostics_source(
    overview: MarketOverviewResponse,
    intermarket: list[MarketIntermarketItem],
    rotation_groups: list[MarketSectorRotationGroup],
) -> str:
    has_rotation = any(item.return_10d_pct is not None for group in rotation_groups for item in group.items)
    if overview.source == "database" or intermarket or has_rotation:
        return "database"
    if overview.source == "synthetic_fixture":
        return "synthetic_fixture"
    return "missing"


def _market_diagnostics_message(
    source: str,
    overview: MarketOverviewResponse,
    breadth: BreadthResponse,
    intermarket: list[MarketIntermarketItem],
    rotation_groups: list[MarketSectorRotationGroup],
) -> str:
    if source == "missing":
        return "Keine gecachten Marktdaten gefunden. Starte refresh_prices und danach refresh_breadth."
    missing_parts = []
    if overview.source != "database":
        missing_parts.append("MarketSnapshot")
    if breadth.source != "database":
        missing_parts.append("Breadth")
    if not intermarket:
        missing_parts.append("Intermarket-Indizes")
    if not rotation_groups:
        missing_parts.append("Sektor-ETFs")
    if missing_parts:
        return "Teilweise Cache-Abdeckung fehlt: " + ", ".join(missing_parts) + "."
    return "Diagnose aus vorberechneten Snapshots und gecachten Price-Bars."


def _market_diagnostics_summary(
    warning_count: int,
    defensive_lead: bool | None,
    intermarket: list[MarketIntermarketItem],
) -> str:
    if warning_count == 0:
        return "Keine aktiven Markt-Warnzeichen in der täglichen Checkliste."
    if defensive_lead:
        return f"{warning_count} Warnzeichen; defensive Sektoren führen kurzfristig."
    if _has_intermarket_divergence(intermarket):
        return f"{warning_count} Warnzeichen; wichtige Indizes bestätigen Stärke nicht einheitlich."
    if warning_count <= 2:
        return f"{warning_count} Warnzeichen; Umfeld bleibt handelbar, aber selektiv."
    return f"{warning_count} Warnzeichen; Risiko reduzieren und neue Käufe stark filtern."


def _has_intermarket_divergence(items: list[MarketIntermarketItem]) -> bool:
    if len(items) < 2:
        return False
    return any(item.at_20d_high for item in items) and any(
        item.dist_to_20d_high_pct is not None and item.dist_to_20d_high_pct < -2
        for item in items
    )


def _intermarket_detail(items: list[MarketIntermarketItem]) -> str:
    if not items:
        return "Keine Intermarket-Indexdaten im Cache."
    return " · ".join(
        f"{item.name}: {_format_optional_pct(item.dist_to_20d_high_pct)} zum 20T-Hoch" for item in items
    )


def _tone_for_intermarket(at_20d_high: bool, dist_to_high: float | None) -> str:
    if at_20d_high:
        return "good"
    if dist_to_high is None:
        return "neutral"
    if dist_to_high >= -2:
        return "neutral"
    if dist_to_high >= -5:
        return "warning"
    return "bad"


def _intermarket_status(at_20d_high: bool, dist_to_high: float | None) -> str:
    if at_20d_high:
        return "20T-Hoch bestätigt"
    if dist_to_high is None:
        return "Referenzhoch fehlt"
    if dist_to_high >= -2:
        return "nahe am 20T-Hoch"
    if dist_to_high >= -5:
        return "hinkt hinterher"
    return "deutlich schwächer"


def _safe_pct_change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous <= 0:
        return None
    return (current / previous - 1) * 100


def _avg_optional(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def _round_optional(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 2)


def _format_optional_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.1f}%"


def _missing_market_ampel(ticker: str, *, logic: MarketAmpelLogic = DEFAULT_MARKET_AMPEL_LOGIC) -> MarketAmpelResponse:
    today = date.today().isoformat()
    return MarketAmpelResponse(
        ruleset_version=AMPEL_RULESET_VERSION,
        rule_origin="user_approved_ibd_webster_dashboard" if logic == "ibd" else "legacy_book",
        rule_notes=_ampel_rule_notes(logic),
        logic=logic,
        as_of=today,
        as_of_time="",
        ticker=ticker,
        name=MARKET_AMPEL_INDEXES.get(ticker, ticker),
        source="missing",
        data_status="missing",
        message=(
            f"Keine gecachten OHLCV-Bars für {ticker}. Starte auf der Jobs-Seite refresh_prices "
            "mit Preset all oder market_core."
        ),
        warning_count=0,
        breadth_mode="wachsam",
        volatility_regime="Nicht berechnet",
        vix_regime="n/a",
        hero=MarketAmpelHero(
            mode="Nicht berechnet",
            tone="neutral",
            action="Price-Cache laden, danach Marktampel erneut öffnen.",
            reasons=["Keine Benchmark-Kurse im Cache.", "Die API führt keine Live-yfinance-Ladung im Klickpfad aus."],
        ),
        phase_info=MarketAmpelPhaseInfo(
            phase="neutral",
            label="NEUTRAL",
            reason="Keine ausreichenden Kursdaten für die Trendwende-Ampel.",
            action="Marktdaten laden.",
            tone="neutral",
            next_step="Price-Cache laden. Danach kann die Ampel die erste Marktphase bestimmen.",
        ),
        lights=_ampel_lights("neutral", logic=logic),
        cycle=MarketAmpelCycle(diagnostics=["Keine Kursdaten im Cache"]),
        change_cards=[],
        distance_tiles=[],
        warning_checks=[],
        chart_points=[],
        chart_markers=[],
    )


def _normalize_ampel_ticker(value: str) -> str:
    clean = str(value or "").strip().upper()
    if clean in MARKET_AMPEL_INDEXES:
        return clean
    if clean in {"S&P 500", "SP500", "SPY", "^SPX"}:
        return "^GSPC"
    if clean in {"NASDAQ", "NASDAQ 100", "NASDAQ COMPOSITE", "QQQ", "NDX"}:
        return "^IXIC"
    if clean in {"RUSSELL", "RUSSELL 2000", "IWM"}:
        return "^RUT"
    return MARKET_TREND_BENCHMARK


def _load_cached_index_ohlcv(ticker: str, *, start_date: date) -> tuple[list[MarketOhlcvPoint], str | None]:
    # Q02: never substitute ETF prices or ETF volume for an index.
    try:
        rows = market_repository.load_cached_ohlcv(ticker, start_date=start_date)
    except MarketRepositoryUnavailable:
        return [], None
    return (rows, ticker) if rows else ([], None)


def _volume_series_unusable(rows: Sequence[MarketOhlcvPoint]) -> bool:
    volumes = [float(point.volume or 0) for point in rows]
    positive = [value for value in volumes if value > 0]
    if len(positive) < min(20, max(1, len(rows) // 4)):
        return True
    return len({round(value) for value in positive[-60:]}) <= 2


def _merge_proxy_volume(
    price_rows: Sequence[MarketOhlcvPoint],
    volume_rows: Sequence[MarketOhlcvPoint],
) -> list[MarketOhlcvPoint]:
    volume_by_date = {point.date: float(point.volume or 0) for point in volume_rows if point.volume and point.volume > 0}
    if not volume_by_date:
        return list(price_rows)
    merged: list[MarketOhlcvPoint] = []
    for point in price_rows:
        merged.append(
            MarketOhlcvPoint(
                ticker=point.ticker,
                date=point.date,
                open=point.open,
                high=point.high,
                low=point.low,
                close=point.close,
                volume=volume_by_date.get(point.date, point.volume),
                fetched_at=point.fetched_at,
                ohlc_complete=point.ohlc_complete,
            )
        )
    return merged


def _ampel_data_message(*, ticker: str, price_ticker: str | None) -> str:
    if price_ticker and price_ticker != ticker:
        return (
            f"Marktampel nutzt vorübergehend {price_ticker} als Proxy, weil {ticker} noch nicht im Cache liegt. "
            "Starte refresh_prices mit Preset market_core/all, um die echten Indexdaten zu laden."
        )
    return "Marktampel aus gecachten Index-OHLCV-Bars. Keine Live-yfinance-Berechnung im Request-Pfad."


def _ampel_data_status(value: date, *, ticker: str, price_ticker: str | None) -> str:
    if price_ticker and price_ticker != ticker:
        return "fallback"
    return "fresh" if value == completed_us_market_session().date else "stale"


def _legacy_market_action_and_tone(
    phase: str,
    warning_count: int,
    breadth_mode: str,
    vix_regime: str,
    powertrend_state: str = "off",
) -> tuple[str, str, str]:
    return market_recommendation(phase, warning_count, breadth_mode, vix_regime, powertrend_state)


def _ampel_phase_info(
    latest: TrendAmpelPoint,
    *,
    points: Sequence[TrendAmpelPoint],
    anchor_date: str | None,
    floor_mark: float | None,
    startschuss_low: float | None,
    logic: MarketAmpelLogic = DEFAULT_MARKET_AMPEL_LOGIC,
) -> MarketAmpelPhaseInfo:
    if logic == "ibd":
        return _ibd_phase_info(latest, points)
    phase = latest.phase
    last_changed_at, last_change_reason = _last_phase_change(points)
    next_step = _next_phase_step(
        points,
        latest,
        anchor_date=anchor_date,
        floor_mark=floor_mark,
        startschuss_low=startschuss_low,
        logic=logic,
    )
    if phase == "rot":
        if logic == "ibd" and latest.ftd_negated and anchor_date and floor_mark is not None:
            reason = (
                f"Startschuss/FTD negiert. Der Rallyversuch seit {anchor_date} bleibt intakt, "
                f"solange die Bodenmarke {_format_number(floor_mark)} hält."
            )
            action = "Auf einen neuen Startschuss innerhalb des laufenden Rallyversuchs warten."
        else:
            reason = (
                f"Substanzielle Korrektur läuft. Ankertag: {anchor_date}. Bodenmarke: {_format_number(floor_mark)}."
                if anchor_date and floor_mark is not None
                else "Korrekturphase. Warte auf einen positiven Tag oder einen Schluss in der oberen Hälfte der Tageskerze."
            )
            action = (
                "Abwarten und den Markt auf Stabilisierung beobachten."
                if logic == "ibd"
                else "Nicht kaufen. Beobachte den Markt auf Stabilisierung."
            )
        return MarketAmpelPhaseInfo(
            phase=phase,
            label="ROT - Abwarten",
            reason=reason,
            action=action,
            tone="bad",
            next_step=next_step,
            last_changed_at=last_changed_at,
            last_change_reason=last_change_reason,
        )
    if phase == "gelb_startschuss":
        reason = (
            f"Startschuss erkannt. Ankertag: {anchor_date}. Validierungslinie: {_format_number(startschuss_low)}."
            if anchor_date and startschuss_low is not None
            else "Startschuss aktiv."
        )
        return MarketAmpelPhaseInfo(
            phase=phase,
            label="GELB - Startschuss",
            reason=reason,
            action="Erste Positionen eröffnen, aber nur mit klarem Setup und kleiner Größe.",
            tone="warning",
            next_step=next_step,
            last_changed_at=last_changed_at,
            last_change_reason=last_change_reason,
        )
    if phase == "gelb_rally_unter_druck":
        return MarketAmpelPhaseInfo(
            phase=phase, label="GELB - Rally unter Druck", tone="warning",
            reason="Follow Through Day negiert. Der Rallyversuch bleibt aktiv, solange das maßgebliche Rallytief hält.",
            action="Für eine erneute Aufwärtsbestätigung ist ein neuer gültiger Follow Through Day erforderlich.",
            next_step=next_step, last_changed_at=last_changed_at, last_change_reason=last_change_reason,
        )
    if phase == "gelb_trend_unter_druck":
        return MarketAmpelPhaseInfo(
            phase=phase,
            label="GELB - Trend unter Druck",
            reason=latest.phase_reason or "Ein bestehender Aufwärtstrend wurde technisch beschädigt.",
            action="Keine aggressiven Neueinstiege. Auf eine qualifizierte Rückeroberung der 21-EMA oder ein Rot-Signal achten.",
            tone="warning",
            next_step=next_step,
            last_changed_at=last_changed_at,
            last_change_reason=last_change_reason,
        )
    if phase == "gruen":
        reason = (
            "Erholung bestätigt; der frühere Startschuss/FTD bleibt negiert. Bodenmarke hält."
            if logic == "ibd" and latest.ftd_negated
            else f"Startschuss hält. Kurs bleibt über dem Startschuss-Tief {_format_number(startschuss_low)}."
            if startschuss_low is not None
            else "Startschuss bestätigt."
        )
        return MarketAmpelPhaseInfo(
            phase=phase,
            label="GRÜN - Bestätigung",
            reason=reason,
            action="Frühe Bestätigungsphase. Exponierung vorsichtig aufbauen.",
            tone="good",
            next_step=next_step,
            last_changed_at=last_changed_at,
            last_change_reason=last_change_reason,
        )
    if phase == "aufwaertstrend":
        return MarketAmpelPhaseInfo(
            phase=phase,
            label="AUFWÄRTSTREND",
            reason=(
                "Höhere Swing-Hochs und Swing-Tiefs bestätigt; drei vollständige Tage über 21-EMA und 50-SMA, "
                "steigende Durchschnittslinien und stabile MA-Reihenfolge."
            ),
            action="Offensiv handeln. Viele kleine Positionen und beste Läufer aufstocken.",
            tone="good",
            next_step=next_step,
            last_changed_at=last_changed_at,
            last_change_reason=last_change_reason,
        )
    return MarketAmpelPhaseInfo(
        phase="neutral",
        label="NEUTRAL",
        reason="Keine substanzielle Korrektur erkannt. Die Trendwende-Ampel ist nicht aktiv.",
        action="Normale Marktbeobachtung. Ampel greift erst bei substanziellem Drawdown.",
        tone="neutral",
        next_step=next_step,
        last_changed_at=last_changed_at,
        last_change_reason=last_change_reason,
    )


def _ibd_phase_info(latest: TrendAmpelPoint, points: Sequence[TrendAmpelPoint]) -> MarketAmpelPhaseInfo:
    changed_at, changed_reason = _last_phase_change(points)
    if latest.phase == "rot":
        label = "ROT - Rallyversuch" if latest.anchor_date else "ROT - Korrektur"
        reason = (f"Rallyversuch seit {latest.anchor_date}; Bodenmarke {_format_number(latest.floor_mark)}. Noch kein gültiger Startschuss."
                  if latest.anchor_date else "Korrekturphase; noch kein aktiver Rallyversuch.")
        tone, action = "bad", "Stabilisierung und einen gültigen Startschuss dieses Index abwarten."
    elif latest.phase == "gruen":
        label, tone = "GRÜN - Aufwärtstrend bestätigt", "good"
        reason = f"Gültiger Startschuss vom {latest.startschuss_date}; FTD-Tief {_format_number(latest.startschuss_low)}. Strenge Trendqualität wird separat geprüft."
        if latest.ftd_negated:
            reason = "Etablierter Aufwärtstrend über der 21-EMA erholt; der frühere Startschuss bleibt historisch negiert. Bodenmarke hält."
        action = "Frühen Aufwärtstrend selektiv nutzen; Bodenmarke, Startschusstief und Warnzeichen beachten."
    elif latest.phase == "gelb_rally_unter_druck":
        label, tone = "GELB - Rally unter Druck", "warning"
        reason = "Startschuss per Schlusskurs negiert; Anker, Bodenmarke und Rallytag bleiben erhalten."
        action = "Für eine erneute Bestätigung ist ein neuer gültiger Startschuss erforderlich."
    elif latest.phase == "gelb_trend_unter_druck":
        label, tone = "GELB - Trend unter Druck", "warning"
        reason = latest.phase_reason or "Neue technische Beschädigung seit dem Startschuss."
        action = "Risiken prüfen; auf qualifizierte Erholung oder die maßgeblichen Preisgrenzen achten."
    else:
        label, tone, reason, action = "NEUTRAL", "neutral", "Noch keine Korrektur nach der Dashboard-Näherung erkannt.", "Index und eigenständige Warnzeichen beobachten."
    return MarketAmpelPhaseInfo(
        phase=latest.phase, label=label, reason=reason, tone=tone, action=action,
        next_step=_next_phase_step(points, latest, anchor_date=latest.anchor_date,
            floor_mark=latest.floor_mark, startschuss_low=latest.startschuss_low, logic="ibd"),
        last_changed_at=changed_at, last_change_reason=changed_reason,
    )


def _last_phase_change(points: Sequence[TrendAmpelPoint]) -> tuple[str | None, str | None]:
    """Return the most recent real phase transition, not cycle-marker changes."""
    if len(points) < 2:
        return None, None
    for index in range(len(points) - 1, 0, -1):
        current = points[index]
        previous = points[index - 1]
        if current.phase != previous.phase:
            reason = current.phase_reason or (
                f"Wechsel von {_phase_label(previous.phase)} zu {_phase_label(current.phase)}."
            )
            return current.date, reason
    return None, None


def _daily_cycle_events(previous: TrendAmpelPoint, current: TrendAmpelPoint) -> list[MarketAmpelCycleEvent]:
    events = []
    if previous.anchor_date and previous.anchor_date != current.anchor_date:
        reason = (
            f"Tagestief {_format_number(current.low)} unter Bodenmarke {_format_number(previous.floor_mark)}"
            if previous.phase == current.phase == "rot"
            else current.phase_reason or "Rallyversuch beendet"
        )
        events.append(MarketAmpelCycleEvent(
            date=current.date, kind="rally_ended", anchor_date=previous.anchor_date,
            floor_mark=previous.floor_mark, startschuss_date=previous.startschuss_date,
            startschuss_low=previous.startschuss_low, session_low=current.low, reason=reason,
        ))
    if current.anchor_date and current.anchor_date != previous.anchor_date:
        events.append(MarketAmpelCycleEvent(
            date=current.date, kind="anchor_set", anchor_date=current.anchor_date, floor_mark=current.floor_mark,
            reason=(
                "Positiver Tag" if current.close is not None and previous.close is not None and current.close > previous.close
                else "Schluss in der oberen Hälfte der Tageskerze"
            ) + f"; Bodenmarke {_format_number(current.floor_mark)}",
        ))
    if current.anchor_date and (current.startschuss_date == current.date or (
        current.ftd_negated and not previous.ftd_negated
    )):
        confirmed = current.startschuss_date == current.date
        events.append(MarketAmpelCycleEvent(
            date=current.date, kind="ftd_confirmed" if confirmed else "ftd_negated",
            anchor_date=current.anchor_date, floor_mark=current.floor_mark,
            startschuss_date=current.startschuss_date, startschuss_low=current.startschuss_low,
            session_low=current.low,
            reason=(
                f"Gültiger Startschuss; FTD-Tief {_format_number(current.startschuss_low)}"
                if confirmed else
                f"Schlusskurs {_format_number(current.close)} unter FTD-Tief {_format_number(current.startschuss_low)}"
            ),
        ))
    if current.anchor_date and current.ftd_intraday_undercut and not current.ftd_negated:
        events.append(MarketAmpelCycleEvent(
            date=current.date, kind="ftd_intraday_undercut", anchor_date=current.anchor_date,
            floor_mark=current.floor_mark, startschuss_date=current.startschuss_date,
            startschuss_low=current.startschuss_low, session_low=current.low,
            reason=f"FTD-Tief {_format_number(current.startschuss_low)} intraday unterschritten; Schluss {_format_number(current.close)} hält die Marke. Startschuss bleibt gültig.",
        ))
    return events


def _cycle_events(points: Sequence[TrendAmpelPoint]) -> list[MarketAmpelCycleEvent]:
    return [
        event
        for index in range(1, len(points))
        for event in _daily_cycle_events(points[index - 1], points[index])
    ]


def _last_cycle_event(points: Sequence[TrendAmpelPoint]) -> MarketAmpelCycleEvent | None:
    for index in range(len(points) - 1, 0, -1):
        events = _daily_cycle_events(points[index - 1], points[index])
        if events:
            return events[-1]
    return None


def _index_for_date(points: Sequence[TrendAmpelPoint], value: str | None) -> int | None:
    if not value:
        return None
    for index in range(len(points) - 1, -1, -1):
        if points[index].date == value:
            return index
    return None


def _ampel_recovery(
    points: Sequence[TrendAmpelPoint], anchor_index: int | None, *, logic: MarketAmpelLogic,
) -> MarketAmpelRecovery | None:
    latest = points[-1]
    if latest.phase != "rot" or anchor_index is None or anchor_index == 0 or not latest.price_data_complete:
        return None

    previous_high = points[anchor_index - 1].high_52w
    high = max(
        (point for point in points[anchor_index:] if point.price_data_complete and point.high is not None),
        key=lambda point: point.high or 0,
        default=None,
    )
    new_high = high if high and previous_high is not None and (high.high or 0) > previous_high else None
    above_sma50 = latest.close is not None and latest.sma50 is not None and latest.close > latest.sma50
    rising_structure = latest.market_structure == "up"
    if not above_sma50 and not rising_structure and not (new_high and new_high.date == latest.date):
        return None

    rally_day = len(points) - anchor_index
    minimum_day = 4 if logic == "ibd" else 6
    missing = []
    if rally_day < minimum_day:
        missing.append(f"Rallytag {rally_day}, frühestens Tag {minimum_day}")
    if latest.pct_change is None:
        missing.append("Tagesveränderung fehlt")
    elif latest.pct_change < 1.0:
        change = f"{latest.pct_change:+.2f}".replace(".", ",")
        missing.append(f"Tagesveränderung {change} % · benötigt werden mindestens +1,0 %")
    previous_volume = points[-2].volume
    if not latest.volume or latest.volume <= 0 or not previous_volume or previous_volume <= 0:
        missing.append("Indexvolumen für den Vortagsvergleich fehlt")
    elif latest.volume <= previous_volume:
        missing.append("Indexvolumen war höchstens so hoch wie am Vortag")
    return MarketAmpelRecovery(
        rally_day=rally_day,
        above_sma50=above_sma50,
        rising_structure=rising_structure,
        high_date=new_high.date if new_high else None,
        high=new_high.high if new_high else None,
        missing_ftd_conditions=missing,
    )


def _next_phase_step(
    points: Sequence[TrendAmpelPoint],
    latest: TrendAmpelPoint,
    *,
    anchor_date: str | None,
    floor_mark: float | None,
    startschuss_low: float | None,
    logic: MarketAmpelLogic = DEFAULT_MARKET_AMPEL_LOGIC,
) -> str:
    """Explain the next state transition from already calculated daily data."""
    phase = latest.phase
    if logic == "ibd":
        if latest.ftd_negated and latest.established_since is None:
            return "Neuer gültiger Startschuss ab Rallytag 4 erforderlich: mindestens +1%, höheres positives Indexvolumen als am Vortag und intakte Bodenmarke."
        if phase == "gruen":
            if latest.ftd_negated:
                return "Etablierter Aufwärtstrend erholt; der frühere FTD bleibt historisch negiert. Bodenmarke und eigene 10%-Risikogrenze weiter überwachen."
            return "Startschuss bestätigt den frühen Aufwärtstrend bereits. Trendqualität und Powertrend bleiben unabhängig; Bodenmarke, FTD-Tief und 10%-Risikogrenze überwachen."
        if phase == "gelb_trend_unter_druck":
            return "Erholung nach zwei neuen Schlusskursen über der 21-EMA und mindestens 0,1 ATR21 Abstand. Eine ungünstige MA-Reihenfolge blockiert diese Erholung nicht."
        if phase == "rot":
            anchor_index = _index_for_date(points, latest.anchor_date)
            if anchor_index is None:
                return "Ankertag abwarten: positiver Schluss oder Schluss in der oberen Hälfte der tatsächlichen, um den Vortagesschluss erweiterten Spanne."
            rally_day = len(points) - anchor_index
            return f"Rallytag {rally_day}. Für sofort GRÜN: frühestens Rallytag 4, mindestens +1%, höheres positives Indexvolumen als am Vortag und intakte Bodenmarke {_format_number(floor_mark)}."
        return "Die automatische Korrekturerkennung ist eine Dashboard-Näherung: 8% Rückgang oder Schwäche unter 50-SMA bei 3% Rückgang bzw. drei rollierenden Distributionstagen."
    if phase == "gelb_rally_unter_druck":
        return "Neuer gültiger FTD erforderlich: mindestens +1%, höheres Volumen als am Vortag und intaktes Rallytief; Rallytage zählen weiter. Ein Rallytiefbruch oder schwere Marktschwäche führt zu Rot."
    if phase == "rot":
        anchor_index = _index_for_date(points, latest.anchor_date)
        if anchor_index is None or floor_mark is None:
            return (
                "Für GELB - Startschuss braucht es zuerst einen Ankertag: positiver Schlusskurs "
                "oder Schluss in der oberen Hälfte der Tageskerze."
            )
        completed_days = max(0, len(points) - 1 - anchor_index)
        required_offset = 3 if logic == "ibd" else 5
        remaining_days = max(0, required_offset - completed_days)
        start_rule = (
            "Tagesplus von mindestens +1,0%, Volumen über dem Vortag und ein Tagestief "
            f"nicht unter der Bodenmarke {_format_number(floor_mark)}."
        )
        if remaining_days:
            return (
                f"Für GELB - Startschuss fehlen noch {remaining_days} vollständige Handelstage seit dem Ankertag. "
                f"Danach braucht es: {start_rule}"
            )
        return f"Für GELB - Startschuss braucht es: {start_rule}"

    if phase == "gelb_startschuss":
        start_index = _index_for_date(points, latest.startschuss_date)
        completed_days = max(0, len(points) - 1 - start_index) if start_index is not None else 0
        remaining_days = max(0, GREEN_CONFIRMATION_DAYS - completed_days)
        timing = (
            f"Noch {remaining_days} vollständige Handelstage seit dem Startschuss. "
            if remaining_days
            else "Die zeitliche Mindestbedingung ist erfüllt. "
        )
        return (
            f"Für GRÜN: {timing}Zusätzlich braucht es entweder einen weiteren Akkumulationstag "
            "(+1,0%, Volumen über Vortag) oder drei Schlusskurse über der 21-EMA."
        )

    if phase == "gruen":
        missing: list[str] = []
        if latest.close is None or latest.sma200 is None or latest.close <= latest.sma200:
            missing.append("Schlusskurs über der 200-SMA")
        if latest.consec_low_above_21 < 3:
            missing.append(f"{latest.consec_low_above_21}/3 Tage mit Tagestief über 21-EMA")
        if latest.consec_low_above_50 < 3:
            missing.append(f"{latest.consec_low_above_50}/3 Tage mit Tagestief über 50-SMA")
        if latest.ma_order_streak < 3:
            missing.append(f"{latest.ma_order_streak}/3 Tage korrekte MA-Ordnung")
        if latest.ema21_rising is not True:
            missing.append("steigende 21-EMA")
        if latest.sma50_rising is not True:
            missing.append("steigende 50-SMA")
        if latest.market_structure != "up":
            missing.append("bestätigte höhere Swing-Hochs und Swing-Tiefs")
        return "Für AUFWÄRTSTREND fehlen: " + "; ".join(missing) + "." if missing else (
            "Alle Bedingungen für AUFWÄRTSTREND liegen vor; die nächste abgeschlossene Tageskerze bestätigt den Wechsel."
        )

    if phase == "aufwaertstrend":
        return "Keine höhere Stufe. Der Aufwärtstrend bleibt aktiv, solange keine Rückstufungs- oder Rot-Bedingung erfüllt ist."

    if phase == "gelb_trend_unter_druck":
        pressure_start = _index_for_last_phase_change(points, "gelb_trend_unter_druck")
        closes_above = _consecutive_closes_above_ema(points, start_index=pressure_start)
        missing: list[str] = []
        if closes_above < 2:
            missing.append(f"{closes_above}/2 neuen Schlusskursen über 21-EMA")
        if latest.close is None or latest.sma50 is None or latest.close <= latest.sma50:
            missing.append("Schlusskurs über 50-SMA")
        if latest.close is None or latest.sma200 is None or latest.close <= latest.sma200:
            missing.append("Schlusskurs über 200-SMA")
        if latest.ma_order is not True:
            missing.append("korrekter MA-Ordnung")
        detail = "; ".join(missing) if missing else "zwei bestätigten Schlusskursen über der 21-EMA"
        return (
            f"Für die Erholung fehlen: {detail}. Mit Aufwärtsstruktur geht es direkt in den AUFWÄRTSTREND, "
            "sonst zunächst auf GRÜN."
        )

    if logic == "ibd":
        return (
            "Ein neuer IBD-Rallyversuch wird bei mindestens 8% Drawdown oder früherer technischer Schwäche "
            "unter der 50-SMA beobachtet (ab 3% Drawdown oder drei aktiven Distributionstagen)."
        )
    return (
        "Ein neuer Ampelzyklus beginnt erst bei einer Korrektur: mindestens 10% Drawdown vom relevanten Hoch "
        "oder Schlusskurs unter 50-SMA bei mindestens vier aktiven Distributionstagen."
    )


def _index_for_last_phase_change(points: Sequence[TrendAmpelPoint], phase: str) -> int:
    for index in range(len(points) - 1, 0, -1):
        if points[index].phase == phase and points[index - 1].phase != phase:
            return index
    return 0


def _consecutive_closes_above_ema(points: Sequence[TrendAmpelPoint], *, start_index: int) -> int:
    count = 0
    for point in reversed(points[start_index:]):
        if point.close is None or point.ema21 is None or point.close <= point.ema21:
            break
        count += 1
    return count


def _ampel_lights(phase: str, *, logic: MarketAmpelLogic = DEFAULT_MARKET_AMPEL_LOGIC, anchor_active: bool = False) -> list[MarketAmpelLight]:
    if logic == "ibd":
        return [
            MarketAmpelLight(key="rot", label="ROT - Korrektur", active=phase == "rot" and not anchor_active, tone="bad", rule="Dashboard-Näherung erkennt die Korrektur. Noch kein aktiver Ankertag."),
            MarketAmpelLight(key="rallyversuch", label="ROT - Rallyversuch", active=phase == "rot" and anchor_active, tone="bad", rule="Ankertag und Bodenmarke sind gesetzt. Für GRÜN fehlt ein gültiger Startschuss."),
            MarketAmpelLight(key="gruen", label="GRÜN - Aufwärtstrend bestätigt", active=phase == "gruen", tone="good", rule="Gültiger Startschuss ab Rallytag 4 mit mindestens +1% und höherem Vortagsvolumen bestätigt sofort GRÜN. Strenge Trendqualität bleibt separat."),
            MarketAmpelLight(key="gelb_trend_unter_druck", label="GELB - Trend unter Druck", active=phase == "gelb_trend_unter_druck", tone="warning", rule="Neue technische Beschädigung nach dem Startschuss. Erholung über 21-EMA benötigt keine vollständige MA-Reihenfolge."),
            MarketAmpelLight(key="gelb_rally_unter_druck", label="GELB - Rally unter Druck", active=phase == "gelb_rally_unter_druck", tone="warning", rule="Startschuss per Schlusskurs negiert, Bodenmarke intakt. Neuer Startschuss im selben Versuch erforderlich."),
        ]
    active_key = phase
    rot_rule = (
        "ROT beobachtet in der IBD Logik einen Rallyversuch bereits ab 8% Drawdown oder bei früherer Schwäche unter der 50-SMA."
        if logic == "ibd"
        else "ROT wird bei mindestens 10% Drawdown vom relevanten Hoch, bestätigter Abwärtsstruktur oder einer harten Bruchregel aktiv."
    )
    start_rule = (
        "GELB - STARTSCHUSS ist ab Rally Day 4 möglich: mindestens +1,0%, Volumen über Vortag und Bodenmarke intakt."
        if logic == "ibd"
        else "GELB - STARTSCHUSS wird frühestens ab Tag 5 nach dem Ankertag aktiv: mindestens +1,0%, Volumen über Vortag und Tagestief nicht unter der Bodenmarke."
    )
    rules = {
        "rot": rot_rule,
        "gelb_startschuss": start_rule,
        "gruen": f"GRÜN benötigt mindestens {GREEN_CONFIRMATION_DAYS} vollständige Handelstage nach dem Startschuss sowie einen weiteren Akkumulationstag oder drei Schlusskurse über der 21-EMA.",
        "aufwaertstrend": "AUFWÄRTSTREND benötigt höhere Swing-Hochs und -Tiefs, drei vollständige Tage über 21-EMA und 50-SMA, drei Tage korrekte MA-Ordnung sowie steigende 21-EMA und 50-SMA.",
        "gelb_trend_unter_druck": "GELB - TREND UNTER DRUCK wird bei nachhaltigem 21-EMA-Bruch, deutlichem 50-SMA-Bruch, negativer Kreuzung oder bestätigtem Strukturbruch aktiv. Reine Warnhäufung ändert die Phase nicht.",
    }
    lights = [
        MarketAmpelLight(key="rot", label="ROT", active=active_key == "rot", rule=rules["rot"], tone="bad"),
        MarketAmpelLight(
            key="gelb_startschuss",
            label="GELB - STARTSCHUSS",
            active=active_key == "gelb_startschuss",
            rule=rules["gelb_startschuss"],
            tone="warning",
        ),
        MarketAmpelLight(
            key="gruen",
            label="GRÜN",
            active=active_key == "gruen",
            rule=rules["gruen"],
            tone="good",
        ),
        MarketAmpelLight(
            key="aufwaertstrend",
            label="AUFWÄRTSTREND",
            active=active_key == "aufwaertstrend",
            rule=rules["aufwaertstrend"],
            tone="good",
        ),
        MarketAmpelLight(
            key="gelb_trend_unter_druck",
            label="GELB - TRENDDRUCK",
            active=active_key == "gelb_trend_unter_druck",
            rule=rules["gelb_trend_unter_druck"],
            tone="warning",
        ),
    ]
    if logic == "ibd":
        lights.append(MarketAmpelLight(key="gelb_rally_unter_druck", label="GELB - RALLY UNTER DRUCK",
            active=active_key == "gelb_rally_unter_druck", tone="warning",
            rule="FTD per Schlusskurs negiert, Rallytief intakt; neuer FTD erforderlich."))
    if phase == "neutral":
        return [item.model_copy(update={"active": False}) for item in lights]
    return lights


def _ampel_cycle(
    latest: TrendAmpelPoint,
    *,
    rally_day: int | None = None,
    last_event: MarketAmpelCycleEvent | None = None,
) -> MarketAmpelCycle:
    diagnostics = []
    if latest.anchor_date is None:
        diagnostics.append("Kein aktiver Rallyversuch")
    if latest.ftd_negated:
        diagnostics.append("Startschuss/FTD ist negiert")
    diagnostics.append(f"Marktstruktur: {_market_structure_label(latest.market_structure)}")
    return MarketAmpelCycle(
        active_dist_count=latest.active_dist_count,
        rolling_dist_count_25=latest.rolling_dist_count_25,
        distribution_cycle_start_date=latest.distribution_cycle_start_date,
        phase_reason_code=latest.phase_reason_code,
        rally_day=rally_day,
        last_event=last_event,
        anchor_date=latest.anchor_date,
        anchor_current=latest.anchor_date is not None,
        floor_mark=latest.floor_mark,
        floor_current=latest.floor_mark is not None,
        floor_distance_pct=_safe_pct_change(latest.close, latest.floor_mark),
        startschuss_low=latest.startschuss_low,
        startschuss_current=not latest.ftd_negated and latest.startschuss_low is not None,
        startschuss_distance_pct=_safe_pct_change(latest.close, latest.startschuss_low),
        startschuss_bonus=latest.startschuss_bonus,
        ftd_negated=latest.ftd_negated,
        ftd_intraday_undercut=latest.ftd_intraday_undercut,
        startschuss_date=latest.startschuss_date,
        ma_order=latest.ma_order,
        market_structure=latest.market_structure,
        uptrend_high=latest.uptrend_high,
        phase_reason=latest.phase_reason,
        diagnostics=diagnostics,
    )


def _ampel_reasons(
    latest: TrendAmpelPoint,
    *,
    warning_count: int,
    breadth_mode: str,
    vix_regime: str,
    anchor_date: str | None,
    floor_mark: float | None,
    startschuss_low: float | None,
) -> list[str]:
    return [
        _ampel_reason_line(latest, anchor_date=anchor_date, floor_mark=floor_mark, startschuss_low=startschuss_low),
        f"Aktive Warnzeichen: {warning_count}",
        f"Abstand zur 50-SMA: {_format_optional_pct(latest.dist_50sma_pct)}",
        f"Marktstruktur: {_market_structure_label(latest.market_structure)}",
        f"Marktbreite Gleichgewichtete Indizes: {_breadth_mode_label(breadth_mode)}",
        f"VIX-Regime: {vix_regime}",
    ][:5]


def _ampel_reason_line(
    latest: TrendAmpelPoint,
    *,
    anchor_date: str | None,
    floor_mark: float | None,
    startschuss_low: float | None,
) -> str:
    if latest.phase == "gelb_startschuss":
        if anchor_date and startschuss_low is not None:
            return f"Trendwende-Ampel: GELB - Startschuss aktiv seit {anchor_date} · Startschuss-Tief {_format_number(startschuss_low)}"
        return "Trendwende-Ampel: GELB - Startschuss aktiv"
    if latest.phase == "gelb_rally_unter_druck":
        return "Trendwende-Ampel: GELB - Rally unter Druck · FTD negiert; Rallyversuch aktiv, neuer FTD erforderlich"
    if latest.phase == "gelb_trend_unter_druck":
        return f"Trendwende-Ampel: GELB - Trend unter Druck · {latest.phase_reason or 'technische Beschädigung'}"
    if latest.phase == "gruen":
        if latest.ftd_negated:
            return "Trendwende-Ampel: GRÜN - Erholung bestätigt; früherer Startschuss/FTD bleibt negiert"
        if startschuss_low is not None:
            return f"Trendwende-Ampel: GRÜN - Startschuss bestätigt · Absicherung über {_format_number(startschuss_low)}"
        return "Trendwende-Ampel: GRÜN - Startschuss bestätigt"
    if latest.phase == "aufwaertstrend":
        return "Trendwende-Ampel: AUFWÄRTSTREND - MA-Ordnung bestätigt"
    if latest.phase == "rot":
        if floor_mark is not None:
            return f"Trendwende-Ampel: ROT - Korrektur aktiv · Bodenmarke {_format_number(floor_mark)}"
        return "Trendwende-Ampel: ROT - Korrektur aktiv"
    return "Trendwende-Ampel: NEUTRAL - kein aktiver Zyklus"


def _ampel_change_cards(
    *,
    latest: TrendAmpelPoint,
    previous: TrendAmpelPoint | None,
    warning_count: int,
    breadth_mode: str,
    volatility: VolatilityResponse,
    index_name: str,
    as_of_time: str = "",
) -> list[MarketAmpelChangeCard]:
    cards: list[MarketAmpelChangeCard] = []
    if latest.pct_change is not None:
        cards.append(
            MarketAmpelChangeCard(
                title=f"Heute {index_name}",
                value=f"{latest.pct_change:+.2f}%",
                detail=f"Schlusskurs {_format_number(latest.close)}",
                detail2=(f"Kursdatum: {_format_date_de(latest.date)}"
                         + (f" · Cache-Abruf: {_format_time_de(as_of_time)}" if as_of_time else "")),
                detail3=f"52W-Hoch: {_format_optional_pct(latest.dist_52w_pct)}",
                tone="good" if latest.pct_change >= 0 else "bad",
                arrow="up" if latest.pct_change >= 0 else "down",
            )
        )
    dist_now = latest.dist_count_25
    dist_prev = previous.dist_count_25 if previous else dist_now
    delta = dist_now - dist_prev
    quality = "Gut" if dist_now < 4 else ("Häufung" if dist_now < 6 else "Kritisch")
    cards.append(
        MarketAmpelChangeCard(
            title="Distribution",
            value=f"{dist_now} aktive Dist.-Tage",
            detail=f"Gegenüber gestern: {delta:+d}" if delta else "Gegenüber gestern: unverändert",
            detail2=(f"Aufwärtszyklus seit {latest.distribution_cycle_start_date}" if latest.active_dist_count is not None
                     else "Rollierender Rückblick über 25 Sitzungen"),
            tone="good" if dist_now < 4 else ("warning" if dist_now < 6 else "bad"),
            quality=quality,
        )
    )
    previous_label = _ampel_phase_label(previous.phase if previous else "")
    phase_label = _ampel_phase_label(latest.phase)
    if latest.phase == "gelb_startschuss":
        detail = (
            f"Startschuss-Tief {_format_number(latest.startschuss_low)} · {warning_count} Warnzeichen"
            if latest.startschuss_low is not None
            else f"Startschuss aktiv · {warning_count} Warnzeichen"
        )
    elif latest.phase == "gelb_trend_unter_druck":
        detail = f"{latest.phase_reason or 'Trend beschädigt'} · {warning_count} Warnzeichen"
    elif latest.phase == "gruen":
        detail = f"Startschuss bestätigt · {warning_count} Warnzeichen"
    else:
        detail = (
            f"Wechsel von {previous_label} auf {phase_label}"
            if previous_label != phase_label
            else f"Unverändert seit gestern · {warning_count} Warnzeichen"
        )
    cards.append(
        MarketAmpelChangeCard(
            title="Trendwende-Ampel",
            value=phase_label,
            detail=detail,
            tone=_tone_for_phase(latest.phase),
        )
    )
    vol_latest = volatility.points[-1] if volatility.points else None
    if vol_latest is not None:
        cards.append(
            MarketAmpelChangeCard(
                title="Volatilität",
                value=f"VIX {vol_latest.vix_close:.1f}" if vol_latest.vix_close is not None else "VIX n/a",
                detail=f"Regime: {vol_latest.vix_regime}",
                detail2=f"VIX Stand: {_format_date_de(vol_latest.date)}" if vol_latest.vix_close is not None else None,
                tone=_tone_for_vix_regime(vol_latest.vix_regime),
            )
        )
    cards.append(
        MarketAmpelChangeCard(
            title="EW-Breite",
            value=_breadth_mode_label(breadth_mode),
            detail="RSP/QQEW gegen 52W-Hoch, 3 Handelstage bestätigt",
            tone=_tone_for_breadth_mode(breadth_mode),
        )
    )
    return cards[:4]


def _ampel_distance_tiles(latest: TrendAmpelPoint, *, index_name: str) -> list[MarketAmpelDistanceTile]:
    d50_threshold = 7.0 if "Nasdaq" in index_name else 5.0
    tiles = []
    if latest.dist_21ema is None:
        tiles.append(_distance_tile("21-EMA Abstand", "-", "-", "neutral", "Kurzfristiger Abstand in ATR-Einheiten"))
    elif latest.dist_21ema < 0:
        tiles.append(
            _distance_tile(
                "21-EMA Abstand",
                f"{latest.dist_21ema:.1f} ATR",
                "Darunter",
                "bad",
                "Kurzfristiger Abstand in ATR-Einheiten",
            )
        )
    elif latest.dist_21ema > 3.0:
        tiles.append(
            _distance_tile(
                "21-EMA Abstand",
                f"{latest.dist_21ema:.1f} ATR",
                "Überdehnt",
                "warning",
                "Kurzfristiger Abstand in ATR-Einheiten",
            )
        )
    else:
        tiles.append(
            _distance_tile(
                "21-EMA Abstand",
                f"{latest.dist_21ema:.1f} ATR",
                "OK",
                "good",
                "Kurzfristiger Abstand in ATR-Einheiten",
            )
        )

    tiles.append(_sma_distance_tile("10-SMA", latest.dist_10sma_pct, "Sehr kurzfristiger Trendabstand"))
    if latest.dist_50sma_pct is None:
        tiles.append(_distance_tile("50-SMA", "-", "-", "neutral", "Mittelfristiger Trendabstand"))
    elif latest.dist_50sma_pct < 0:
        tiles.append(
            _distance_tile(
                "50-SMA",
                f"{latest.dist_50sma_pct:+.1f}%",
                "Darunter",
                "bad",
                "Mittelfristiger Trendabstand",
            )
        )
    elif latest.dist_50sma_pct > d50_threshold:
        tiles.append(
            _distance_tile(
                "50-SMA",
                f"{latest.dist_50sma_pct:+.1f}%",
                "Überdehnt",
                "warning",
                f"Schwelle {d50_threshold:.0f}% für {index_name}",
            )
        )
    else:
        tiles.append(
            _distance_tile(
                "50-SMA",
                f"{latest.dist_50sma_pct:+.1f}%",
                "OK",
                "good",
                "Mittelfristiger Trendabstand",
            )
        )
    tiles.append(_sma_distance_tile("200-SMA", latest.dist_200sma_pct, "Langfristiger Trendabstand"))
    return tiles


def _build_ampel_warning_checks(
    *,
    points: Sequence[TrendAmpelPoint],
    latest: TrendAmpelPoint,
    intermarket: list[MarketIntermarketItem],
    defensive_lead: bool | None,
    defensive_spread_pct: float | None,
    index_name: str,
) -> list[MarketAmpelWarningCheck]:
    checks: list[MarketAmpelWarningCheck] = []
    neg_reversals = latest.neg_reversals_10d
    pos_reversals = latest.pos_reversals_10d
    checks.append(
        _ampel_warning_check(
            "Bärische Intraday-Umkehrungen (10T)",
            neg_reversals < 3,
            f"{neg_reversals} neg. / {pos_reversals} pos. Umkehrungen",
            neg_reversals >= 3,
        )
    )
    low_cr_5d = latest.low_cr_5d
    checks.append(
        _ampel_warning_check(
            "Closing Range Häufung (5T)",
            low_cr_5d < 3,
            f"{low_cr_5d}/5 Tage Schluss im unteren 25%",
            low_cr_5d >= 3,
        )
    )
    stall_10d = sum(1 for point in points[-10:] if point.is_stall)
    checks.append(
        _ampel_warning_check("Stau-Tage (10T)", stall_10d < 3, f"{stall_10d} Stau-Tage", stall_10d >= 3)
    )
    dist_count = latest.dist_count_25
    checks.append(
        _ampel_warning_check(
            "Distributionstage des Zyklus" if latest.active_dist_count is not None else "Distributionstage rollierend (25T)",
            dist_count < 4,
            f"{dist_count} Dist.-Tage (Schwelle: 4)",
            dist_count >= 4,
        )
    )
    loss_gain_ratio = latest.loss_gain_ratio_10d or 0.0
    loss_day_warning = latest.loss_days_10d > latest.gain_days_10d
    loss_day_critical = loss_day_warning and loss_gain_ratio >= 2.0
    checks.append(
        _ampel_warning_check(
            "Verlusttage/Gewinntage (10T)",
            not loss_day_warning,
            f"{latest.loss_days_10d} Verlusttage / {latest.gain_days_10d} Gewinntage · Verhältnis {loss_gain_ratio:.1f}:1 · negativ sobald Verlusttage überwiegen",
            loss_day_warning,
            tone="bad" if loss_day_critical else "warning",
        )
    )
    d50_threshold = 7.0 if "Nasdaq" in index_name else 5.0
    if latest.dist_50sma_pct is not None:
        d50_warning = latest.dist_50sma_pct > d50_threshold
        checks.append(
            _ampel_warning_check(
                "Überdehnt über 50-SMA",
                not d50_warning,
                (
                    f"{latest.dist_50sma_pct:+.1f}% zur 50-SMA "
                    f"(Überdehnungsschwelle: +{d50_threshold:.0f}%)"
                ),
                d50_warning,
            )
        )
    if latest.dist_21ema is not None:
        under_21 = latest.dist_21ema < 0
        over_21 = latest.dist_21ema > 3.0
        checks.append(
            _ampel_warning_check(
                "Kurs unter 21-EMA",
                not under_21,
                f"{latest.dist_21ema:.1f} ATR unter 21-EMA" if under_21 else f"{latest.dist_21ema:.1f} ATR über 21-EMA",
                under_21,
            )
        )
        checks.append(
            _ampel_warning_check(
                "Überdehnt über 21-EMA (>3 ATR)",
                not over_21,
                f"{latest.dist_21ema:.1f} ATR über 21-EMA",
                over_21,
            )
        )
    under_200 = latest.sma200 is not None and latest.close is not None and latest.close < latest.sma200
    under_50 = latest.sma50 is not None and latest.close is not None and latest.close < latest.sma50
    if latest.green_below_sma200:
        checks.append(
            _ampel_warning_check(
                "Grün, aber unter der 200-SMA",
                False,
                "Die frühe Marktbestätigung ist aktiv, der langfristige Aufwärtstrend ist jedoch noch nicht bestätigt.",
                True,
                code="green_below_sma200",
            )
        )
    elif latest.sma200 is not None and latest.close is not None:
        checks.append(
            _ampel_warning_check(
                "Kurs unter 200-SMA" if under_200 else "Kurs über 200-SMA",
                not under_200,
                "Unter 200-SMA" if under_200 else "OK",
                under_200,
            )
        )
    if latest.sma50 is not None and latest.close is not None:
        checks.append(_ampel_warning_check(
            "Kurs unter 50-SMA" if under_50 else "Kurs über 50-SMA",
            not under_50,
            "Unter 50-SMA" if under_50 else "OK",
            under_50,
        ))
    declining_up_volume = bool(latest.up_vol_declining)
    checks.append(
        _ampel_warning_check(
            "Volumen an Aufwärtstagen",
            not declining_up_volume,
            "Abnehmendes Vol." if declining_up_volume else "OK",
            declining_up_volume,
        )
    )
    intermarket_divergence = _has_intermarket_divergence(intermarket)
    if intermarket:
        checks.append(
            _ampel_warning_check(
                "Intermarket-Konvergenz",
                not intermarket_divergence,
                _intermarket_detail(intermarket),
                intermarket_divergence,
            )
        )
    if defensive_lead is not None:
        checks.append(
            _ampel_warning_check(
                "Sektorrotation in Defensive" if defensive_lead else "Keine Sektorrotation in Defensive",
                not defensive_lead,
                f"Spread: {_format_optional_pct(defensive_spread_pct)}",
                bool(defensive_lead),
            )
        )
    failing_rally = _detect_failing_rally(points)
    if failing_rally is None:
        checks.append(
            MarketAmpelWarningCheck(
                label="Erholungsquote >=50%",
                passed=True,
                detail="Keine relevante Korrektur im 60T-Fenster erkannt; Erholungsquote aktuell nicht anwendbar.",
                active_warning=False,
                tone="neutral",
            )
        )
    elif failing_rally.drop_from_high_pct <= 5:
        checks.append(
            MarketAmpelWarningCheck(
                label="Erholungsquote >=50%",
                passed=True,
                detail=(
                    f"Rückgang vom Hoch {failing_rally.drop_from_high_pct:.1f}% "
                    "liegt unter der Prüfschwelle von 5%; Erholungsquote aktuell nicht kritisch."
                ),
                active_warning=False,
                tone="neutral",
            )
        )
    else:
        weak_recovery = failing_rally.recovered_drop_pct < 50
        checks.append(
            _ampel_warning_check(
                "Erholungsquote >=50%",
                not weak_recovery,
                (
                    f"Rückgang vom Hoch {failing_rally.drop_from_high_pct:.1f}%, "
                    f"Rückeroberung {failing_rally.recovered_drop_pct:.0f}% des Rückgangs "
                    f"(Schwelle: 50%), aktueller Abstand zum Hoch {failing_rally.current_below_high_pct:.1f}%"
                ),
                weak_recovery,
            )
        )
    return checks


def _ampel_warning_check(
    label: str,
    passed: bool,
    detail: str,
    active_warning: bool,
    *,
    tone: str | None = None,
    code: str | None = None,
) -> MarketAmpelWarningCheck:
    return MarketAmpelWarningCheck(
        code=code,
        label=label,
        passed=passed,
        detail=detail,
        active_warning=active_warning,
        tone="good" if passed else tone or "warning",
    )


def _ampel_chart_points(points: Sequence[TrendAmpelPoint]) -> list[MarketAmpelChartPoint]:
    return [
        MarketAmpelChartPoint(
            ruleset_version=AMPEL_RULESET_VERSION,
            active_dist_count=point.active_dist_count,
            rolling_dist_count_25=point.rolling_dist_count_25,
            trend_quality_confirmed=point.trend_quality_confirmed,
            date=point.date,
            open=point.open,
            high=point.high,
            low=point.low,
            close=point.close,
            volume=point.volume,
            ema21=point.ema21,
            sma10=point.sma10,
            sma50=point.sma50,
            sma200=point.sma200,
            vol_sma50=point.vol_sma50,
            dist_52w_pct=point.dist_52w_pct,
            consec_low_above_21=point.consec_low_above_21,
            consec_low_above_50=point.consec_low_above_50,
            consec_low_above_200=point.consec_low_above_200,
            ema21_held=bool(point.ema21_held),
            sma50_held=bool(point.sma50_held),
            sma200_held=bool(point.sma200_held),
            up_vol_declining=bool(point.up_vol_declining),
            phase=point.phase,
            is_distribution=bool(point.is_distribution),
            is_stall=bool(point.is_stall),
            intraday_reversal_down=bool(point.intraday_reversal_down),
            intraday_reversal_up=bool(point.intraday_reversal_up),
        )
        for point in points
    ]


def _ampel_chart_markers(
    chart_points: Sequence[MarketAmpelChartPoint],
    latest: TrendAmpelPoint,
    *,
    anchor_date: str | None,
    floor_mark: float | None,
) -> list[MarketAmpelChartMarker]:
    markers: list[MarketAmpelChartMarker] = []
    if anchor_date:
        markers.append(MarketAmpelChartMarker(key="anchor", date=anchor_date, label="Ankertag", color="#f59e0b"))
    for point in chart_points:
        if point.is_distribution:
            markers.append(
                MarketAmpelChartMarker(
                    key=f"dist-{point.date}",
                    date=point.date,
                    label="Distributionstag",
                    value=point.close,
                    color="#111827",
                )
            )
        elif point.is_stall:
            markers.append(
                MarketAmpelChartMarker(
                    key=f"stall-{point.date}",
                    date=point.date,
                    label="Stau",
                    value=point.close,
                    color="#fbbf24",
                )
            )
    return markers[-8:]


@dataclass(frozen=True)
class FailingRally:
    recovered_drop_pct: float
    drop_from_high_pct: float
    rebound_from_low_pct: float
    current_below_high_pct: float


def _detect_failing_rally(points: Sequence[TrendAmpelPoint]) -> FailingRally | None:
    clean = [point for point in points if point.close is not None]
    if len(clean) < 30:
        return None
    recent = clean[-60:]
    high_point = max(recent, key=lambda point: point.close or 0)
    high_index = recent.index(high_point)
    after_high = recent[high_index:]
    if len(after_high) < 5 or high_point.close is None:
        return None
    low_point = min(after_high, key=lambda point: point.close or float("inf"))
    if low_point.close is None or high_point.close <= 0:
        return None
    drop = high_point.close - low_point.close
    if drop / high_point.close < 0.03:
        return None
    latest_close = clean[-1].close
    if latest_close is None:
        return None
    recovery = latest_close - low_point.close
    recovered_drop_pct = max(0.0, recovery / drop * 100)
    rebound_from_low_pct = recovery / low_point.close * 100 if low_point.close > 0 else 0.0
    current_below_high_pct = (latest_close / high_point.close - 1) * 100
    return FailingRally(
        recovered_drop_pct=round(recovered_drop_pct, 1),
        drop_from_high_pct=round(drop / high_point.close * 100, 1),
        rebound_from_low_pct=round(max(0.0, rebound_from_low_pct), 1),
        current_below_high_pct=round(current_below_high_pct, 1),
    )


def _volatility_card_status(volatility: VolatilityResponse, title: str) -> str:
    for card in volatility.status_cards:
        if card.title == title:
            return card.status
    return "n/a"


def _distance_tile(label: str, value: str, indicator: str, tone: str, detail: str) -> MarketAmpelDistanceTile:
    return MarketAmpelDistanceTile(label=label, value=value, indicator=indicator, tone=tone, detail=detail)


def _sma_distance_tile(label: str, value: float | None, detail: str) -> MarketAmpelDistanceTile:
    if value is None:
        return _distance_tile(label, "-", "-", "neutral", detail)
    if value < 0:
        return _distance_tile(label, f"{value:+.1f}%", "Darunter", "bad", detail)
    return _distance_tile(label, f"{value:+.1f}%", "OK", "good", detail)


def _ampel_phase_label(phase: str) -> str:
    return {
        "rot": "ROT",
        "gelb_startschuss": "GELB - Startschuss",
        "gruen": "GRÜN - Frühe Bestätigung",
        "aufwaertstrend": "AUFWÄRTSTREND",
        "gelb_trend_unter_druck": "GELB - Trend unter Druck",
        "gelb_rally_unter_druck": "GELB - Rally unter Druck",
        "neutral": "NEUTRAL",
    }.get(str(phase or "").lower(), str(phase or "-").upper())


def _tone_for_phase(phase: str) -> str:
    if phase in {"gruen", "aufwaertstrend"}:
        return "good"
    if phase in {"gelb_startschuss", "gelb_trend_unter_druck", "gelb_rally_unter_druck", "neutral"}:
        return "warning"
    return "bad"


def _tone_for_breadth_mode(mode: str) -> str:
    if mode == "rueckenwind":
        return "good"
    if mode == "wachsam":
        return "warning"
    return "bad"


def _breadth_mode_label(mode: str) -> str:
    return {
        "rueckenwind": "Rückenwind",
        "wachsam": "Wachsam",
        "schutz": "Schutz",
    }.get(str(mode or "").lower(), "Wachsam")


def _tone_for_vix_regime(regime: str) -> str:
    if regime == "Stress":
        return "bad"
    if regime == "Ruhig":
        return "good"
    if regime == "Neutral":
        return "neutral"
    return "warning"


def _format_number(value: float | None, *, digits: int = 2) -> str:
    if value is None:
        return "-"
    return f"{value:,.{digits}f}"


def _coerce_float(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _format_date_de(value: str) -> str:
    try:
        return date.fromisoformat(value).strftime("%d.%m.%Y")
    except ValueError:
        return value


def _format_time_de(value: str | None) -> str:
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(ZoneInfo("Europe/Berlin"))
    return parsed.strftime("%H:%M")


def _normalize_tickers(tickers: list[str]) -> list[str]:
    return list(dict.fromkeys(ticker.strip().upper() for ticker in tickers if ticker.strip()))


def _normalize_phase(value: str) -> str:
    if value == "gelb":
        return "gelb_startschuss"
    if value in {"rot", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "gelb_rally_unter_druck", "neutral"}:
        return value
    return "neutral"


def _normalize_breadth_mode(value: str) -> str:
    if value in {"schutz", "wachsam", "rueckenwind"}:
        return value
    return "wachsam"


def _phase_label(phase: str) -> str:
    return {
        "rot": "Rot",
        "gelb_startschuss": "Gelb - Startschuss",
        "gruen": "Grün",
        "aufwaertstrend": "Aufwärtstrend",
        "gelb_trend_unter_druck": "Gelb - Trend unter Druck",
        "gelb_rally_unter_druck": "Gelb - Rally unter Druck",
        "neutral": "Neutral",
    }.get(phase, "Neutral")


def _action_for_phase(phase: str) -> str:
    if phase == "rot":
        return "Defensiv bleiben, neue Käufe stark filtern und Risiko reduzieren."
    if phase == "gelb_startschuss":
        return "Selektiv bleiben, Positionsgrößen kontrollieren und Breakouts nur mit klarer Bestätigung handeln."
    if phase == "gelb_rally_unter_druck":
        return "Auf einen neuen gültigen FTD achten; Rallytief und unabhängige Verkaufssignale überwachen."
    if phase == "gelb_trend_unter_druck":
        return "Keine aggressiven Neueinstiege; bestehende Risiken eng überwachen und auf Rückeroberung oder Rot-Signal achten."
    if phase == "gruen":
        return "Konstruktiv bleiben, Qualitäts-Setups bevorzugen und Stops diszipliniert nachziehen."
    if phase == "aufwaertstrend":
        return "Der Aufwärtstrend ist bestätigt. Führende Aktien selektiv aufbauen und Risiko regelbasiert steuern."
    return "Marktdaten prüfen und keine großen Risikoänderungen ohne frische Breitenwerte vornehmen."


def _market_structure_label(value: str) -> str:
    return {
        "up": "Höhere Hochs und höhere Tiefs",
        "down": "Tiefere Hochs und tiefere Tiefs",
        "mixed": "Gemischte Swing-Struktur",
        "unknown": "Noch nicht ausreichend bestätigt",
    }.get(str(value or "unknown"), "Noch nicht ausreichend bestätigt")


def _kpis_from_metrics(metrics: dict) -> list[KpiCard]:
    raw_kpis = metrics.get("kpis")
    if isinstance(raw_kpis, list) and raw_kpis:
        return [KpiCard.model_validate(item) for item in raw_kpis]
    return [
        KpiCard(label="Coverage", value=_format_pct(float(metrics.get("coverage_ratio") or 0) * 100), detail="Universe", tone="neutral"),
        KpiCard(label="Adv/Decl", value=f"{metrics.get('advancers', 0)}/{metrics.get('decliners', 0)}", detail="letzter Tag", tone="neutral"),
        KpiCard(label="McClellan", value=f"{float(metrics.get('mcclellan') or 0):+.1f}", detail="A/D Momentum", tone="neutral"),
        KpiCard(label="New Highs/Lows", value=f"{metrics.get('new_highs', 0)}/{metrics.get('new_lows', 0)}", detail="52W Proxy", tone="neutral"),
    ]


def _trend_bar_from_ohlcv(point: MarketOhlcvPoint) -> TrendAmpelBar:
    return TrendAmpelBar(
        date=point.date,
        open=point.open,
        high=point.high,
        low=point.low,
        close=point.close,
        volume=point.volume,
        ohlc_complete=point.ohlc_complete,
    )


def _trend_ampel_metrics(point: TrendAmpelPoint | None, *, ticker: str) -> dict:
    if point is None:
        return {"ticker": ticker, "source": "missing", "message": "Keine Benchmark-OHLCV-Daten im Cache."}
    return {
        "ticker": ticker,
        "market_status": _early_market_status(point),
        "trend_quality": _trend_quality_response(point).model_dump(mode="json"),
        "active_dist_count": point.active_dist_count,
        "rolling_dist_count_25": point.rolling_dist_count_25,
        "distribution_cycle_start_date": point.distribution_cycle_start_date,
        "phase_reason_code": point.phase_reason_code,
        "rule_origin": "user_approved_ibd_webster_dashboard" if point.logic == "ibd" else "legacy_book",
        "logic": point.logic,
        "ruleset_version": AMPEL_RULESET_VERSION,
        "ftd_negated": point.ftd_negated,
        "ftd_intraday_undercut": point.ftd_intraday_undercut,
        "startschuss_date": point.startschuss_date,
        "price_data_complete": point.price_data_complete,
        "powertrend_ruleset_version": POWER_TREND_RULESET_VERSION,
        "powertrend_state": point.powertrend_state,
        "powertrend_start_date": point.powertrend_start_date,
        "powertrend_pressure_since": point.powertrend_pressure_since,
        "powertrend_formally_active": point.powertrend_formally_active,
        "source": "database",
        "as_of": point.date,
        "phase": point.phase,
        "phase_label": _ibd_phase_info(point, [point]).label if point.logic == "ibd" else _phase_label(point.phase),
        "close": point.close,
        "anchor_date": point.anchor_date,
        "floor_mark": point.floor_mark,
        "startschuss_low": point.startschuss_low,
        "startschuss_bonus": point.startschuss_bonus,
        "dist_count_25": point.dist_count_25,
        "market_structure": point.market_structure,
        "uptrend_high": point.uptrend_high,
        "phase_reason": point.phase_reason,
    }


def _trend_ampel_from_metrics(metrics: dict) -> MarketTrendAmpel | None:
    raw = metrics.get("trend_ampel")
    if not isinstance(raw, dict) or raw.get("source") == "missing":
        return None
    if "logic" not in raw:
        raw = {**raw, "logic": metrics.get("market_ampel_logic") or "current"}
    return MarketTrendAmpel.model_validate(raw)


def _combined_market_action(
    *,
    trend_phase: str,
    breadth_action: str,
    breadth_mode: str,
    volatility_regime: str,
    warning_count: int = 0,
    powertrend_state: str = "off",
) -> str:
    action = market_recommendation(
        trend_phase, warning_count, breadth_mode, volatility_regime, powertrend_state,
    )[2]
    return f"Trend-Ampel {_phase_label(trend_phase)}. {action}"


def _format_pct(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.1f}%"


def _data_status_for_date(value: date) -> str:
    return "fresh" if value == expected_us_market_session().date else "stale"


def _overview_action(*, phase: str, snapshot, metrics: dict, trend_ampel=None) -> str:
    # Recompute even for old snapshots so stale recommendation text cannot survive
    # a policy change or a change of the selected index/Powertrend state.
    return _combined_market_action(
        trend_phase=phase,
        breadth_action="",
        breadth_mode=_normalize_breadth_mode(snapshot.breadth_mode),
        volatility_regime=snapshot.volatility_regime or "Nicht berechnet",
        warning_count=snapshot.warning_count,
        powertrend_state=(trend_ampel.powertrend_state or "off")
        if trend_ampel and trend_ampel.logic == "ibd" else "off",
    )


def _market_snapshot_message(
    snapshot_date: date,
    metrics: dict,
    *,
    index_ticker: str = MARKET_TREND_BENCHMARK,
) -> str:
    status = _data_status_for_date(snapshot_date)
    coverage = float(metrics.get("coverage_ratio") or 0)
    index_name = MARKET_AMPEL_INDEXES.get(_normalize_ampel_ticker(index_ticker), index_ticker)
    prefix = f"MarketSnapshot aus Postgres; Index-Kontext {index_name}"
    if status == "stale":
        prefix = f"MarketSnapshot ist älter; Index-Kontext {index_name}"
    return f"{prefix}; Coverage {_format_pct(coverage * 100)}. Bei Bedarf refresh_prices und refresh_breadth starten."


def _breadth_metadata_with_legacy_fallback(rows: Sequence) -> dict:
    latest_meta = dict(rows[-1].metadata_json or {}) if rows else {}
    historic_loaded_universe = max(
        (
            int((row.metadata_json or {}).get("loaded_universe") or (row.metadata_json or {}).get("covered_count") or 0)
            for row in rows
        ),
        default=0,
    )
    if "loaded_universe" not in latest_meta and historic_loaded_universe:
        latest_meta["loaded_universe"] = historic_loaded_universe
    requested_raw = latest_meta.get("universe_size") or latest_meta.get("requested_universe")
    try:
        requested = int(requested_raw) if requested_raw else 0
    except (TypeError, ValueError):
        requested = 0
    loaded = int(latest_meta.get("loaded_universe") or 0)
    if requested and loaded and "coverage_ratio" not in latest_meta:
        latest_meta["coverage_ratio"] = loaded / requested
    return latest_meta


def _metadata_int(metadata: Mapping[str, object], *keys: str) -> int:
    for key in keys:
        value = metadata.get(key)
        if value is None or value == "":
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return 0


def _metadata_float(metadata: Mapping[str, object], *keys: str) -> float | None:
    for key in keys:
        value = metadata.get(key)
        if value is None or value == "":
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


def _period_return_pct(rows: Sequence[MarketOhlcvPoint], *, days: int) -> float | None:
    if len(rows) <= days:
        return None
    latest = rows[-1].close
    previous = rows[-days - 1].close
    return _safe_pct_change(latest, previous)


def _format_compact_number(value: float | None) -> str:
    if value is None:
        return "-"
    abs_value = abs(value)
    if abs_value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.1f} Mrd."
    if abs_value >= 1_000_000:
        return f"{value / 1_000_000:.1f} Mio."
    if abs_value >= 1_000:
        return f"{value / 1_000:.1f} Tsd."
    return f"{value:.0f}"


def _nh_nl_ratio_label_and_tone(value: float | None) -> tuple[str, str]:
    if value is None:
        return "nicht verfügbar", "neutral"
    if value > 3:
        return "sehr breit getragene Rallye", "good"
    if value >= 1.5:
        return "solider Aufwärtstrend", "good"
    if value >= 0.9:
        return "unentschiedener Markt oder Konsolidierung", "neutral"
    if value >= 0.5:
        return "bärischer Unterton", "warning"
    if value >= 0.2:
        return "breiter Abverkauf", "bad"
    return "Kapitulationszone", "bad"


def _breadth_message(breadth_date: date, metadata: dict) -> str:
    status = _data_status_for_date(breadth_date)
    loaded = int(metadata.get("loaded_universe") or metadata.get("covered_count") or 0)
    daily_covered = int(metadata.get("daily_covered_count") or metadata.get("covered_count") or 0)
    universe_size = int(metadata.get("universe_size") or 0)
    coverage = float(metadata.get("coverage_ratio") or 0)
    prefix = "Breitenwerte aus Postgres"
    if status == "stale":
        prefix = "Breitenwerte sind älter"
    daily_note = f", letzter Tag {daily_covered} Titel" if daily_covered and daily_covered != loaded else ""
    return f"{prefix}; Coverage {_format_pct(coverage * 100)} ({loaded}/{universe_size}{daily_note})."


def _pct(count: int, total: int) -> float | None:
    if total <= 0:
        return None
    return count / total * 100


def _ema(value: float, *, previous: float | None, period: int) -> float:
    alpha = 2 / (period + 1)
    return value if previous is None else alpha * value + (1 - alpha) * previous


def _point_high(point: MarketPricePoint | MarketOhlcvPoint) -> float:
    return float(getattr(point, "high", point.close) or point.close)


def _point_low(point: MarketPricePoint | MarketOhlcvPoint) -> float:
    return float(getattr(point, "low", point.close) or point.close)


def _point_volume(point: MarketPricePoint | MarketOhlcvPoint) -> float:
    volume = getattr(point, "volume", 0.0)
    try:
        return max(0.0, float(volume or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _trailing_return(values: list[float | None], periods: int) -> float | None:
    if len(values) <= periods:
        return None
    current = values[-1]
    previous = values[-1 - periods]
    if current is None or previous is None or previous <= 0:
        return None
    return (current / previous - 1) * 100


def _empty_volatility():
    return VolatilityResponse(as_of="", source="missing", regime="Nicht verfügbar", status_cards=[], points=[])


def _optional_market_component(name, loader, empty, errors):
    import logging
    try:
        return loader()
    except Exception:
        logging.getLogger(__name__).exception("Market component failed: %s", name)
        errors.append(f"{name}: Abruf fehlgeschlagen")
        return empty
