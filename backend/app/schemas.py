from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.notification_preferences import NotificationPreferences


class FinancialInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class PortfolioDatedInput(FinancialInput):
    @field_validator("date", "buy_date", "pivot_tag", check_fields=False)
    @classmethod
    def valid_booking_date(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError as exc:
            raise ValueError("Datum muss ein gültiges Kalenderdatum im Format JJJJ-MM-TT sein.") from exc


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ServiceFreshness(BaseModel):
    name: str
    status: Literal["fresh", "stale", "missing"]
    as_of: str
    lag_minutes: int
    detail: str = ""
    metadata: dict = Field(default_factory=dict)


class FreshnessResponse(BaseModel):
    generated_at: datetime
    services: list[ServiceFreshness]


class SystemReadinessCheck(BaseModel):
    name: str
    status: Literal["ok", "warning", "error", "unknown"]
    required: bool
    detail: str
    latency_ms: int | None = None
    metadata: dict = Field(default_factory=dict)


class SystemReadinessResponse(BaseModel):
    status: Literal["ready", "degraded", "not_ready"]
    generated_at: datetime
    checks: list[SystemReadinessCheck]


class KpiCard(BaseModel):
    label: str
    value: str
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]


class MarketAmpelCycleEvent(BaseModel):
    date: str
    kind: Literal["anchor_set", "rally_ended", "ftd_confirmed", "ftd_negated", "ftd_intraday_undercut"]
    anchor_date: str
    floor_mark: float | None = None
    startschuss_date: str | None = None
    startschuss_low: float | None = None
    session_low: float | None = None
    reason: str


class MarketTrendQualityCheck(BaseModel):
    code: str
    label: str
    passed: bool
    detail: str


class MarketTrendQuality(BaseModel):
    confirmed: bool
    as_of: str
    confirmed_since: str | None = None
    established_since: str | None = None
    label: str
    passed_count: int
    total_count: int
    checks: list[MarketTrendQualityCheck]
    rule_origin: Literal["dashboard"] = "dashboard"
    explanation: str = "Zusätzliche Buch-/Dashboard-Bestätigung. Sie verändert den frühen Marktstatus und den Rallytag nicht."


class MarketTrendAmpel(BaseModel):
    market_status: str | None = None
    trend_quality: MarketTrendQuality | None = None
    active_dist_count: int | None = None
    rolling_dist_count_25: int | None = None
    distribution_cycle_start_date: str | None = None
    phase_reason_code: str | None = None
    rule_origin: str = "legacy"
    last_changed_at: str | None = None
    last_change_reason: str | None = None
    last_cycle_event: MarketAmpelCycleEvent | None = None
    previous_phase: str | None = None
    previous_phase_as_of: str | None = None
    logic: Literal["current", "ibd"] = "current"
    ruleset_version: str = "legacy"
    ftd_negated: bool = False
    ftd_intraday_undercut: bool = False
    startschuss_date: str | None = None
    price_data_complete: bool = True
    ticker: str
    as_of: str
    phase: Literal["rot", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "gelb_rally_unter_druck", "neutral"]
    phase_label: str
    close: float | None = None
    anchor_date: str | None = None
    floor_mark: float | None = None
    startschuss_low: float | None = None
    startschuss_bonus: bool | None = None
    dist_count_25: int = 0
    market_structure: Literal["up", "down", "mixed", "unknown"] = "unknown"
    uptrend_high: float | None = None
    phase_reason: str | None = None
    powertrend_ruleset_version: str = "legacy"
    powertrend_state: Literal["off", "on", "under_pressure"] = "off"
    powertrend_start_date: str | None = None
    powertrend_pressure_since: str | None = None
    powertrend_formally_active: bool = False
    source: Literal["database", "missing", "synthetic_fixture"] = "database"


class MarketAmpelHero(BaseModel):
    mode: str
    tone: Literal["good", "neutral", "warning", "bad"]
    action: str
    reasons: list[str]


class MarketAmpelLight(BaseModel):
    key: Literal["rot", "rallyversuch", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "gelb_rally_unter_druck"]
    label: str
    active: bool
    rule: str
    tone: Literal["good", "neutral", "warning", "bad"]


class MarketAmpelPhaseInfo(BaseModel):
    phase: Literal["rot", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "gelb_rally_unter_druck", "neutral"]
    label: str
    reason: str
    action: str
    tone: Literal["good", "neutral", "warning", "bad"]
    next_step: str = ""
    last_changed_at: str | None = None
    last_change_reason: str | None = None


class MarketAmpelCycle(BaseModel):
    active_dist_count: int | None = None
    rolling_dist_count_25: int | None = None
    distribution_cycle_start_date: str | None = None
    phase_reason_code: str | None = None
    rally_day: int | None = None
    last_event: MarketAmpelCycleEvent | None = None
    anchor_date: str | None = None
    anchor_current: bool = False
    floor_mark: float | None = None
    floor_current: bool = False
    floor_distance_pct: float | None = None
    startschuss_low: float | None = None
    startschuss_current: bool = False
    startschuss_distance_pct: float | None = None
    startschuss_bonus: bool | None = None
    ftd_negated: bool = False
    ftd_intraday_undercut: bool = False
    startschuss_date: str | None = None
    ma_order: bool | None = None
    market_structure: Literal["up", "down", "mixed", "unknown"] = "unknown"
    uptrend_high: float | None = None
    phase_reason: str | None = None
    diagnostics: list[str] = Field(default_factory=list)


class MarketAmpelChangeCard(BaseModel):
    title: str
    value: str
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]
    detail2: str | None = None
    detail3: str | None = None
    arrow: Literal["up", "down", "flat"] | None = None
    quality: str | None = None


class MarketAmpelDistanceTile(BaseModel):
    label: str
    value: str
    indicator: str
    tone: Literal["good", "neutral", "warning", "bad"]
    detail: str


class MarketAmpelWarningCheck(BaseModel):
    code: str | None = None
    label: str
    passed: bool
    detail: str
    active_warning: bool
    tone: Literal["good", "neutral", "warning", "bad"]


class MarketAmpelChartPoint(BaseModel):
    ruleset_version: str = "legacy"
    active_dist_count: int | None = None
    rolling_dist_count_25: int | None = None
    trend_quality_confirmed: bool | None = None
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: float | None = None
    ema21: float | None = None
    sma10: float | None = None
    sma50: float | None = None
    sma200: float | None = None
    vol_sma50: float | None = None
    dist_52w_pct: float | None = None
    consec_low_above_21: int = 0
    consec_low_above_50: int = 0
    consec_low_above_200: int = 0
    ema21_held: bool = False
    sma50_held: bool = False
    sma200_held: bool = False
    up_vol_declining: bool = False
    phase: Literal["rot", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "gelb_rally_unter_druck", "neutral"]
    is_distribution: bool = False
    is_stall: bool = False
    intraday_reversal_down: bool = False
    intraday_reversal_up: bool = False


class MarketAmpelChartMarker(BaseModel):
    key: str
    date: str
    label: str
    value: float | None = None
    color: str


class MarketAmpelPowerTrend(BaseModel):
    ruleset_version: str = "legacy"
    enabled: bool = False
    state: Literal["off", "on", "under_pressure"] = "off"
    formal_active: bool = False
    start_date: str | None = None
    pressure_since: str | None = None
    low_above_21_streak: int = 0
    ema21_over_50_streak: int = 0
    sma50_rising_1d: bool = False
    positive_or_flat_day: bool = False
    reason: str = ""


class MarketAmpelRecovery(BaseModel):
    rally_day: int
    above_sma50: bool
    rising_structure: bool
    high_date: str | None = None
    high: float | None = None
    missing_ftd_conditions: list[str]


class MarketAmpelResponse(BaseModel):
    ruleset_version: str = "legacy"
    market_status: str | None = None
    trend_quality: MarketTrendQuality | None = None
    active_dist_count: int | None = None
    rolling_dist_count_25: int | None = None
    distribution_cycle_start_date: str | None = None
    rule_origin: str = "legacy"
    rule_notes: list[str] = Field(default_factory=list)
    recovery: MarketAmpelRecovery | None = None
    component_errors: list[str] = Field(default_factory=list)
    logic: Literal["current", "ibd"] = "current"
    as_of: str
    confirmed_as_of: str = ""
    quote_as_of: str = ""
    intraday: bool = False
    as_of_time: str = ""
    ticker: str
    name: str
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing", "fallback", "partial"]
    message: str = ""
    warning_count: int
    breadth_mode: Literal["schutz", "wachsam", "rueckenwind"]
    volatility_regime: str
    vix_regime: str
    hero: MarketAmpelHero
    phase_info: MarketAmpelPhaseInfo
    lights: list[MarketAmpelLight]
    cycle: MarketAmpelCycle
    cycle_events: list[MarketAmpelCycleEvent] = Field(default_factory=list)
    change_cards: list[MarketAmpelChangeCard]
    distance_tiles: list[MarketAmpelDistanceTile]
    warning_checks: list[MarketAmpelWarningCheck]
    chart_points: list[MarketAmpelChartPoint]
    chart_markers: list[MarketAmpelChartMarker]
    powertrend: MarketAmpelPowerTrend = Field(default_factory=MarketAmpelPowerTrend)


class MarketScoreCriterion(BaseModel):
    id: str
    label: str
    weight: float = Field(ge=0)
    score: float | None = Field(default=None, ge=0, le=100)
    contribution: float | None = None
    evaluation: Literal["rated", "info", "missing", "not_applicable"]
    value: str
    rule: str
    explanation: str = ""


class MarketSubscore(BaseModel):
    key: str
    label: str
    weight: float = Field(ge=0)
    score: float | None = Field(default=None, ge=0, le=100)
    status: str
    tone: Literal["good", "neutral", "warning", "bad"]
    data_status: Literal["complete", "partial", "missing"]
    coverage_pct: float = Field(ge=0, le=100)
    criteria: list[MarketScoreCriterion]


class MarketContextScore(BaseModel):
    key: Literal["index", "breadth", "powertrend", "equal_weight", "volatility"]
    title: str
    scope: str
    score: float | None = Field(default=None, ge=0, le=100)
    status: str
    tone: Literal["good", "neutral", "warning", "bad"]
    data_status: Literal["complete", "partial", "missing"]
    coverage_pct: float = Field(ge=0, le=100)
    subscores: list[MarketSubscore]
    message: str = ""


class MarketContextScoresResponse(BaseModel):
    version: str
    ticker: str
    as_of: str
    phase: str
    informational_only: Literal[True] = True
    scores: list[MarketContextScore]
    notes: list[str] = Field(default_factory=list)


class MarketOverviewResponse(BaseModel):
    as_of: str
    as_of_time: str = ""
    source: Literal["database", "synthetic_fixture", "missing"]
    data_status: Literal["fresh", "stale", "missing", "fallback", "partial"]
    message: str = ""
    phase: Literal["rot", "gelb_startschuss", "gruen", "aufwaertstrend", "gelb_trend_unter_druck", "gelb_rally_unter_druck", "neutral"]
    phase_label: str
    action: str
    warning_count: int
    breadth_mode: Literal["schutz", "wachsam", "rueckenwind"]
    volatility_regime: str
    trend_ampel: MarketTrendAmpel | None = None
    kpis: list[KpiCard]


class BreadthPoint(BaseModel):
    date: str
    advancers: int
    decliners: int
    ad_line: float
    mcclellan: float
    pct_above_50sma: float
    pct_above_200sma: float
    new_highs: int = 0
    new_lows: int = 0


class MarketDeepAnalysisMetric(BaseModel):
    label: str
    value: str
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]


class MarketDeepAnalysisCheck(BaseModel):
    label: str
    passed: bool
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]


class MarketDeepAnalysisPoint(BaseModel):
    date: str
    ad_line: float | None = None
    mcclellan: float | None = None
    new_highs: int = 0
    new_lows: int = 0
    nh_nl_ratio: float | None = None
    pct_above_50sma: float | None = None
    pct_above_200sma: float | None = None
    deemer_ratio: float | None = None


class MarketDeepAnalysisResponse(BaseModel):
    as_of: str
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing"]
    message: str = ""
    universe: str
    coverage_ratio: float
    loaded_universe: int = 0
    requested_universe: int | None = None
    daily_covered_count: int = 0
    valid_for_50sma: int = 0
    valid_for_200sma: int = 0
    nhnl_uses_intraday: bool = False
    metrics: list[MarketDeepAnalysisMetric]
    checks: list[MarketDeepAnalysisCheck]
    points: list[MarketDeepAnalysisPoint]


class BreadthResponse(BaseModel):
    as_of: str
    universe: str
    source: Literal["database", "synthetic_fixture", "missing"]
    data_status: Literal["fresh", "stale", "missing", "fallback", "partial"]
    message: str = ""
    coverage_ratio: float
    loaded_universe: int = 0
    requested_universe: int | None = None
    daily_covered_count: int = 0
    valid_for_50sma: int = 0
    valid_for_200sma: int = 0
    nhnl_uses_intraday: bool = False
    points: list[BreadthPoint]


class MarketBreadthOverviewPoint(BaseModel):
    date: str
    advancers: int
    decliners: int
    advance_decline_ratio: float | None = None
    ad_line: float | None = None
    mcclellan: float | None = None
    new_highs: int = 0
    new_lows: int = 0
    nh_nl_ratio: float | None = None
    pct_above_20sma: float | None = None
    pct_above_50sma: float | None = None
    pct_above_200sma: float | None = None
    up_volume: float | None = None
    down_volume: float | None = None
    up_down_volume_ratio: float | None = None
    deemer_ratio: float | None = None


class MarketBreadthSignal(BaseModel):
    key: str
    title: str
    value: str
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]
    comment: str = ""
    metrics: dict = Field(default_factory=dict)


class MarketBreadthOverviewResponse(BaseModel):
    as_of: str
    intraday: bool = False
    observed_at: datetime | None = None
    universe: str
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing"]
    message: str = ""
    coverage_ratio: float
    coverage_target_ratio: float | None = None
    loaded_universe: int = 0
    covered_universe: int | None = None
    requested_universe: int | None = None
    signals: list[MarketBreadthSignal]
    points: list[MarketBreadthOverviewPoint]


class UniverseStatusResponse(BaseModel):
    key: str
    name: str
    source: str
    member_count: int
    updated_at: datetime | None = None
    sample_tickers: list[str]
    metadata: dict = Field(default_factory=dict)


class UniverseSymbolMappingItem(BaseModel):
    universe_key: str = "us_common_stocks"
    source_ticker: str
    yahoo_symbol: str = ""
    status: Literal["active", "ignored", "unmapped"] = "active"
    source: str = "manual"
    note: str = ""
    confidence: float | None = Field(default=None, ge=0, le=1)
    updated_at: datetime | None = None


class UniverseSymbolMappingReviewResponse(BaseModel):
    source: Literal["database", "fallback", "missing"]
    as_of: str
    universe_key: str
    member_count: int
    mapped_count: int
    ignored_count: int
    unmapped_count: int
    mappings: list[UniverseSymbolMappingItem]
    unmapped_sample: list[str]


class UniverseSymbolMappingUpdateRequest(BaseModel):
    universe_key: str = "us_common_stocks"
    source_ticker: str = Field(min_length=1, max_length=32)
    yahoo_symbol: str = Field(default="", max_length=64)
    status: Literal["active", "ignored"] = "active"
    note: str = ""


class VolatilityStatusCard(BaseModel):
    title: str
    status: str
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]


class VolatilityPoint(BaseModel):
    date: str
    spx_close: float | None = None
    spx_ret_5d: float | None = None
    vix_close: float | None = None
    vix_sma10: float | None = None
    vix_ema21: float | None = None
    vix_ret_5d: float | None = None
    vix_pct_rank_252: float | None = None
    vix_pct_above_sma10: float | None = None
    vix_panic_overextension: bool = False
    vix_regime: str
    vxx_close: float | None = None
    vxx_ema21: float | None = None
    vxx_ret_5d: float | None = None
    vxx_state: str
    vxx_stress_confirmation: bool
    vxx_carry_decay: bool
    vol_regime: str
    fragile_rally: bool


class VolatilityResponse(BaseModel):
    as_of: str
    source: Literal["database", "missing"]
    regime: str
    status_cards: list[VolatilityStatusCard]
    points: list[VolatilityPoint]


class SectorRankingRow(BaseModel):
    ticker: str
    name: str
    rank: int
    return_pct: float
    return_1d_pct: float | None = None
    return_5d_pct: float | None = None
    return_20d_pct: float | None = None


class SectorRankingPoint(BaseModel):
    date: str
    ticker: str
    name: str
    rank: int
    return_pct: float


class SectorRankingResponse(BaseModel):
    as_of: str
    source: Literal["database", "missing", "synthetic_fixture"]
    data_status: Literal["fresh", "stale", "missing", "fallback", "partial"]
    mode: Literal["daily", "weekly"]
    message: str = ""
    rows: list[SectorRankingRow]
    top: list[SectorRankingRow]
    bottom: list[SectorRankingRow]
    history: list[SectorRankingPoint]


class MarketDiagnosticCheck(BaseModel):
    category: Literal["trend", "breadth", "volatility", "warning", "intermarket", "rotation", "data"]
    label: str
    passed: bool
    detail: str
    tone: Literal["good", "neutral", "warning", "bad"]


class MarketIntermarketItem(BaseModel):
    ticker: str
    name: str
    close: float | None = None
    day_pct: float | None = None
    dist_to_20d_high_pct: float | None = None
    at_20d_high: bool
    tone: Literal["good", "neutral", "warning", "bad"]
    status: str


class MarketSectorRotationItem(BaseModel):
    ticker: str
    name: str
    group: Literal["defensive", "offensive"]
    return_10d_pct: float | None = None


class MarketSectorRotationGroup(BaseModel):
    group: Literal["defensive", "offensive"]
    label: str
    avg_return_10d_pct: float | None = None
    items: list[MarketSectorRotationItem]


class MarketDiagnosticsResponse(BaseModel):
    component_errors: list[str] = Field(default_factory=list)
    as_of: str
    source: Literal["database", "synthetic_fixture", "missing"]
    data_status: Literal["fresh", "stale", "missing", "fallback", "partial"]
    message: str = ""
    summary: str
    warning_count: int
    defensive_lead: bool | None = None
    defensive_spread_pct: float | None = None
    checklist: list[MarketDiagnosticCheck]
    intermarket: list[MarketIntermarketItem]
    sector_rotation: list[MarketSectorRotationGroup]


class PriceBarPoint(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float
    adj_close: float | None = None
    volume: float | None = None


class PriceHistoryResponse(BaseModel):
    ticker: str
    name: str = ""
    currency: str = "USD"
    range: Literal["1m", "3m", "6m", "1y", "2y", "5y"]
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing", "fallback", "partial"]
    as_of: str
    expected_as_of: str = ""
    session_phase: Literal["intraday", "closed", "fallback"] = "closed"
    first_date: str | None = None
    last_date: str | None = None
    cache_updated_at: datetime | None = None
    last_close: float | None = None
    change_pct: float | None = None
    points: list[PriceBarPoint]


class PriceRefreshResponse(BaseModel):
    ticker: str
    ok: bool
    refreshed_at: datetime
    refresh: dict = Field(default_factory=dict)
    history: PriceHistoryResponse


class RsLinePoint(BaseModel):
    date: str
    rs: float
    rs_ema21: float | None = None
    rs_ema50: float | None = None


class RsRatingItem(BaseModel):
    ticker: str
    name: str = ""
    date: str
    rating: int | None = Field(default=None, ge=1, le=99)
    score: float | None = None
    percentile: float | None = Field(default=None, ge=0, le=100)
    method: str = ""
    source: str = ""
    universe_size: int = 0
    ret_1m: float | None = None
    ret_3m: float | None = None
    ret_6m: float | None = None
    ret_12m: float | None = None
    excess_return_3m: float | None = None
    excess_return_6m: float | None = None
    excess_return_12m: float | None = None
    near_high_52w: bool | None = None
    new_high_52w: bool | None = None
    rs_ema21: float | None = None
    rs_ema50: float | None = None
    rs_history: list[RsLinePoint] = Field(default_factory=list)


class RsRatingRankingResponse(BaseModel):
    as_of: str
    source: Literal["computed", "csv_latest", "database", "missing"]
    total_count: int = 0
    limit: int = 100
    rows: list[RsRatingItem]


class RsRatingDetailResponse(BaseModel):
    found: bool
    source: Literal["computed", "csv_latest", "database", "missing"]
    item: RsRatingItem | None = None


class StockAssessmentCheck(BaseModel):
    id: str = ""
    category: Literal["fundamental", "technical", "trend", "risk"]
    label: str
    passed: bool
    detail: str
    severity: Literal["info", "warning", "critical"] = "info"


class StockAssessmentSignal(BaseModel):
    category: Literal["positive", "negative", "neutral"]
    label: str
    detail: str = ""
    key: str = ""
    source: str = "price_action"
    score_relevant: bool = True
    display_relevant: bool = True


class StockAssessmentSignalState(BaseModel):
    active: bool
    available: bool
    detail: str = ""


class StockAssessmentScores(BaseModel):
    overall: int = Field(ge=0, le=100)
    technical: float = Field(ge=0, le=100)
    fundamental: float = Field(ge=0, le=100)
    moving_averages: float = Field(ge=0, le=100)
    chart_behavior: int = Field(ge=0, le=100)


class StockAssessmentMetrics(BaseModel):
    last_close: float | None = None
    change_pct: float | None = None
    atr_pct: float | None = None
    volume_ratio_50d: float | None = None
    dollar_volume_mio: float | None = None
    cmf_20: float | None = None
    drawdown_52w_pct: float | None = None
    distance_sma10_pct: float | None = None
    distance_ema21_pct: float | None = None
    distance_sma50_pct: float | None = None
    distance_sma200_pct: float | None = None
    rs_rating: int | None = Field(default=None, ge=1, le=99)
    rs_percentile: float | None = Field(default=None, ge=0, le=100)
    beta: float | None = None
    next_earnings_calendar_days: int | None = None
    next_earnings_trading_days: int | None = None


class StockFundamentalsEpsQuarter(BaseModel):
    fiscal_period: str = ""
    fiscal_year: str = ""
    period_end_date: str | None = None
    period_key: str | None = None
    report_date: str | None = None
    eps_current_quarter: float | None = None
    eps_same_quarter_last_year: float | None = None
    eps_growth_yoy_pct: float | None = None
    flag: str | None = None


class StockFundamentalsAnnualEps(BaseModel):
    fiscal_year: str = ""
    eps_current_year: float | None = None
    eps_previous_year: float | None = None
    eps_growth_yoy_pct: float | None = None
    flag: str | None = None


class StockFundamentalsRevenueQuarter(BaseModel):
    fiscal_period: str = ""
    fiscal_year: str = ""
    period_end_date: str | None = None
    period_key: str | None = None
    report_date: str | None = None
    revenue_current_quarter: float | None = None
    revenue_same_quarter_last_year: float | None = None
    revenue_growth_yoy_pct: float | None = None
    flag: str | None = None


class StockFundamentalsAnnualRevenue(BaseModel):
    fiscal_year: str = ""
    revenue_current_year: float | None = None
    revenue_previous_year: float | None = None
    revenue_growth_yoy_pct: float | None = None
    flag: str | None = None


class StockFundamentalsRoeYear(BaseModel):
    fiscal_year: str = ""
    roe_pct: float | None = None
    net_income: float | None = None
    shareholders_equity: float | None = None
    flag: str | None = None


class StockFundamentalsItem(BaseModel):
    ticker: str
    as_of: str
    source: str
    fiscal_period: str = ""
    quarterly_eps_growth_pct: float | None = None
    annual_eps_growth_pct: float | None = None
    quarterly_revenue_growth_pct: float | None = None
    annual_revenue_growth_pct: float | None = None
    roe_pct: float | None = None
    profit_margin_pct: float | None = None
    trailing_eps: float | None = None
    quarterly_eps_accelerating: bool | None = None
    quarterly_revenue_accelerating: bool | None = None
    institutional_13f_holders: int | None = None
    institutional_holders_delta: int | None = None
    institutional_large_holders: int | None = None
    institutional_large_holders_delta: int | None = None
    institutional_report_period: str | None = None
    next_earnings_date: str | None = None
    beta: float | None = None
    eps_quarter_history: list[StockFundamentalsEpsQuarter] = Field(default_factory=list)
    annual_eps_history: list[StockFundamentalsAnnualEps] = Field(default_factory=list)
    revenue_quarter_history: list[StockFundamentalsRevenueQuarter] = Field(default_factory=list)
    annual_revenue_history: list[StockFundamentalsAnnualRevenue] = Field(default_factory=list)
    roe_history: list[StockFundamentalsRoeYear] = Field(default_factory=list)


class StockFundamentalsResponse(BaseModel):
    ticker: str
    source: Literal["database", "missing"]
    item: StockFundamentalsItem | None = None


class StockFundamentalsUpdateRequest(BaseModel):
    as_of: str | None = None
    source: str = "manual"
    fiscal_period: str = ""
    quarterly_eps_growth_pct: float | None = None
    annual_eps_growth_pct: float | None = None
    quarterly_revenue_growth_pct: float | None = None
    annual_revenue_growth_pct: float | None = None
    roe_pct: float | None = None
    profit_margin_pct: float | None = None
    trailing_eps: float | None = None
    quarterly_eps_accelerating: bool | None = None
    quarterly_revenue_accelerating: bool | None = None
    next_earnings_date: str | None = None
    beta: float | None = None
    eps_quarter_history: list[StockFundamentalsEpsQuarter] = Field(default_factory=list)
    annual_eps_history: list[StockFundamentalsAnnualEps] = Field(default_factory=list)
    revenue_quarter_history: list[StockFundamentalsRevenueQuarter] = Field(default_factory=list)
    annual_revenue_history: list[StockFundamentalsAnnualRevenue] = Field(default_factory=list)
    roe_history: list[StockFundamentalsRoeYear] = Field(default_factory=list)


class StockEarningsWarning(BaseModel):
    next_earnings_date: str | None = None
    calendar_days: int | None = None
    trading_days: int | None = None
    tone: Literal["good", "neutral", "warning", "bad"]
    message: str


class StockAssessmentResponse(BaseModel):
    calculation: dict = Field(default_factory=dict)
    data_quality: dict[str, dict] = Field(default_factory=dict)
    ticker: str
    as_of: str
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing"]
    message: str
    verdict_label: str
    verdict_tone: Literal["good", "neutral", "warning", "bad"]
    verdict_text: str
    fundamentals_available: bool
    scores: StockAssessmentScores
    metrics: StockAssessmentMetrics
    fundamentals: StockFundamentalsItem | None = None
    earnings: StockEarningsWarning | None = None
    checks: list[StockAssessmentCheck]
    chart_signals: list[StockAssessmentSignal]
    chart_signal_states: dict[str, StockAssessmentSignalState] = Field(default_factory=dict)
    drivers: list[str]
    warnings: list[str]
    overall_v2: dict = Field(default_factory=dict)
    technical_v2: dict = Field(default_factory=dict)
    fundamental_v2: dict = Field(default_factory=dict)
    chart_v2: dict = Field(default_factory=dict)
    moving_average_v2: dict = Field(default_factory=dict)
    setup: dict = Field(default_factory=dict)
    eligibility: dict = Field(default_factory=dict)


class StockAssessmentRankingItem(BaseModel):
    calculation: dict = Field(default_factory=dict)
    configuration_current: bool | None = None
    ticker: str
    name: str
    as_of: str
    last_close: float | None = None
    verdict_label: str
    verdict_tone: Literal["good", "neutral", "warning", "bad"]
    overall_score: int
    technical_score: float
    fundamental_score: float
    moving_average_score: float
    chart_behavior_score: int
    rs_rating: int | None = None
    dollar_volume_mio: float | None = None
    atr_pct: float | None = None
    warnings_count: int
    top_warning: str = ""
    top_driver: str = ""
    overall_status: Literal["available", "limited"] = "available"
    available_weight: float = Field(default=1.0, ge=0, le=1)


class StockAssessmentRankingResponse(BaseModel):
    as_of: str
    source: Literal["database", "missing"]
    total_count: int = 0
    limit: int = 50
    rows: list[StockAssessmentRankingItem]


class StockScreeningItem(StockAssessmentRankingItem):
    checks: list[StockAssessmentCheck] = Field(default_factory=list)
    fundamentals_available: bool = False
    rs_line_available: bool = False
    institutional_available: bool = False
    prices_stale: bool = True


class StockScreeningResponse(BaseModel):
    criterion_options: list[dict] = Field(default_factory=list)
    summary: dict = Field(default_factory=dict)
    rows: list[StockScreeningItem]
    total_count: int = 0
    criteria: list[str] = Field(default_factory=list)


class TopDailyStockItem(BaseModel):
    rank: int
    previous_rank: int | None = None
    ticker: str
    name: str
    last_close: float | None = None
    daily_opportunity_score: float
    quality_score: int
    daily_dynamics_score: float
    overall_score: int
    overall_score_delta: float | None = None
    technical_score: float
    technical_score_delta: float | None = None
    fundamental_score: float
    moving_average_score: float
    chart_behavior_score: int
    rs_rating: int | None = None
    rs_rating_delta: float | None = None
    relative_performance_1d: float | None = None
    relative_performance_5d: float | None = None
    volume_ratio: float | None = None
    dollar_volume_mio: float | None = None
    positive_changes: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    components: dict[str, float] = Field(default_factory=dict)


class TopDailyStockResponse(BaseModel):
    as_of: str | None = None
    generated_at: datetime | None = None
    status: Literal["current", "stale", "not_ready"]
    rows: list[TopDailyStockItem] = Field(default_factory=list)


class StockScreeningFilters(BaseModel):
    min_score: int = Field(default=0, ge=0, le=100)
    min_rs: int = Field(default=0, ge=0, le=99)
    min_fundamental: int = Field(default=0, ge=0, le=100)
    max_warnings: int = Field(default=100, ge=0, le=100)
    complete_only: bool = False
    search: str = Field(default="", max_length=100)
    required: list[str] = Field(default_factory=list, max_length=100)
    sort: Literal["overall_score", "technical_score", "fundamental_score", "moving_average_score", "chart_behavior_score", "rs_rating"] = "overall_score"
    page: int = Field(default=0, ge=0)


class StockAssessmentCompareItem(BaseModel):
    rank: int
    ticker: str
    name: str
    as_of: str
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing"]
    verdict_label: str
    verdict_tone: Literal["good", "neutral", "warning", "bad"]
    overall_score: int
    technical_score: float
    fundamental_score: float
    moving_average_score: float
    chart_behavior_score: int
    overall_status: Literal["available", "limited"] = "available"
    available_weight: float = Field(default=1.0, ge=0, le=1)
    price: float | None = None
    perf_1m_pct: float | None = None
    perf_3m_pct: float | None = None
    perf_6m_pct: float | None = None
    drawdown_52w_pct: float | None = None
    atr_pct: float | None = None
    beta: float | None = None
    rs_rating: int | None = Field(default=None, ge=1, le=99)
    above_sma10: bool | None = None
    above_ema21: bool | None = None
    above_sma50: bool | None = None
    above_sma200: bool | None = None
    ma_order: bool | None = None
    fundamental_criteria_passed: int
    fundamental_criteria_total: int
    fundamental_positive: int
    fundamental_negative: int
    fundamental_neutral: int
    technical_positive: int
    technical_negative: int
    technical_neutral: int
    chart_positive: int
    chart_negative: int
    chart_neutral: int
    top_driver: str = ""
    top_warning: str = ""


class StockAssessmentCompareResponse(BaseModel):
    as_of: str
    source: Literal["database", "partial", "missing"]
    requested_tickers: list[str]
    missing_tickers: list[str]
    rows: list[StockAssessmentCompareItem]


class Institutional13FTrendItem(BaseModel):
    ticker: str
    cusip: str
    report_period: str
    previous_period: str | None = None
    holder_count: int
    previous_holder_count: int | None = None
    holder_count_delta: int | None = None
    large_holder_count: int | None = None
    previous_large_holder_count: int | None = None
    large_holder_delta: int | None = None
    total_value_usd: float | None = None
    previous_total_value_usd: float | None = None
    total_value_delta_pct: float | None = None
    total_shares: float | None = None
    previous_total_shares: float | None = None
    total_shares_delta_pct: float | None = None
    trend: Literal["positive", "negative", "neutral", "new", "missing"] = "missing"
    source_url: str = ""


class Matched13FComparison(BaseModel):
    previous_period: str
    reporting_managers_count: int
    matched_holders_count: int
    current_holder_count: int
    previous_holder_count: int
    current_shares: float
    previous_shares: float
    shares_delta_pct: float | None = None
    increased_count: int
    decreased_count: int
    new_positions_count: int
    exited_positions_count: int
    trend: Literal["positive", "negative", "neutral"]


class Preliminary13FReport(BaseModel):
    report_period: str
    holder_count: int
    total_shares: float
    total_value_usd: float
    latest_filing_date: str | None = None
    matched_comparison: Matched13FComparison | None = None


class Institutional13FTrendResponse(BaseModel):
    ticker: str
    source: Literal["database", "missing"]
    as_of: str
    item: Institutional13FTrendItem | None = None
    source_status: dict = Field(default_factory=dict)
    preliminary: Preliminary13FReport | None = None


class Institutional13FRankingResponse(BaseModel):
    source: Literal["database", "missing"]
    as_of: str
    rows: list[Institutional13FTrendItem]


class Sec13FMappingItem(BaseModel):
    cusip: str
    ticker: str
    issuer_name: str = ""
    source: str = ""
    confidence: float | None = None
    updated_at: datetime | None = None


class Sec13FUnmatchedCusipItem(BaseModel):
    cusip: str
    issuer: str = ""
    title: str = ""
    reason: str = ""
    candidate_tickers: str = ""
    current_holder_count: int | None = None
    current_total_value_usd: float | None = None


class Sec13FMappingReviewResponse(BaseModel):
    source: Literal["database", "missing"]
    as_of: str
    mappings: list[Sec13FMappingItem]
    unmatched: list[Sec13FUnmatchedCusipItem]
    unmatched_source_job_id: str = ""


class Sec13FMappingUpdateRequest(BaseModel):
    cusip: str = Field(min_length=9, max_length=16)
    ticker: str = Field(min_length=1, max_length=32)
    issuer_name: str = ""


class PortfolioPosition(BaseModel):
    position_id: str = ""
    base_currency: str = "EUR"
    base_market_value: float | None = None
    base_pnl_abs: float | None = None
    fx_as_of: str | None = None
    fx_source: str = "identity"
    ticker: str
    name: str
    shares: float
    entry_price: float
    current_price: float
    market_value: float
    pnl_pct: float
    weight_pct: float
    atr_pct: float | None = None
    beta: float | None = None
    beta_balancer_score: float | None = None
    risk_contribution: float | None = None
    position_loss_risk: float | None = None
    position_loss_risk_pct: float | None = None
    status: Literal["ok", "watch", "risk", "sell"]
    daily_pnl_abs: float | None = None
    daily_pnl_pct: float | None = None
    previous_close: float | None = None
    previous_close_date: str | None = None
    price_as_of: str | None = None
    quote_as_of: str | None = None
    quote_status: Literal["current", "stale", "missing"] = "missing"
    pnl_abs: float = 0
    currency: str = "EUR"
    buy_date: str | None = None
    pivot_tag: str | None = None
    stop_pct: float | None = None
    stop_price: float | None = None
    broker: str = ""
    account: str = ""
    note: str = ""


class PortfolioPositionsResponse(BaseModel):
    positions: list[PortfolioPosition]


class PortfolioAfterHoursPosition(BaseModel):
    ticker: str
    name: str = ""
    shares: float
    regular_price: float | None = None
    after_hours_price: float | None = None
    after_hours_change: float | None = None
    after_hours_change_pct: float | None = None
    after_hours_value_change: float | None = None
    market_value: float
    market_state: str = ""
    currency: str = "USD"
    source: str = "yfinance"
    available: bool = False
    error_message: str = ""


class PortfolioAfterHoursResponse(BaseModel):
    as_of: datetime
    currency: str = "USD"
    total_market_value: float
    total_after_hours_change: float
    total_after_hours_change_pct: float
    available_count: int
    positions_count: int
    positions: list[PortfolioAfterHoursPosition]


class PortfolioPositionWriteRequest(PortfolioDatedInput):
    create_only: bool = False
    stop_mode: Literal["pct", "price", "none"] | None = None
    ticker: str
    name: str = ""
    shares: float = Field(gt=0, allow_inf_nan=False)
    entry_price: float = Field(gt=0, allow_inf_nan=False)
    current_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    currency: str = "EUR"
    buy_date: str | None = None
    pivot_tag: str | None = None
    stop_pct: float | None = Field(default=7.0, gt=0, le=50)
    stop_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    broker: str = ""
    account: str = ""
    note: str = ""
    record_transaction: bool = True

    @model_validator(mode="after")
    def valid_stop_mode(self):
        if self.stop_mode is None:
            if self.stop_price is not None:
                self.stop_mode = "price"
            elif "stop_pct" in self.model_fields_set:
                self.stop_mode = "pct" if self.stop_pct is not None else "none"
        if self.stop_mode == "price" and self.stop_price is None:
            raise ValueError("Ein Preisstopp benötigt einen Stoppkurs.")
        if self.stop_mode == "pct" and self.stop_pct is None:
            raise ValueError("Ein Prozentstopp benötigt einen Prozentsatz.")
        return self


class PortfolioPositionWriteResponse(BaseModel):
    position: PortfolioPosition


class PortfolioPositionStopRequest(FinancialInput):
    currency: str | None = None
    stop_price: float | None = Field(default=None, gt=0)


class PortfolioPositionDeleteResponse(BaseModel):
    ticker: str
    closed: bool


class PortfolioTransaction(BaseModel):
    id: str
    ticker: str
    date: str
    transaction_type: Literal["buy", "sell", "fee", "dividend", "interest", "tax", "other"] | str
    shares: float
    price: float | None = None
    fees: float = 0
    tax: float = 0
    gross_amount: float | None = None
    net_amount: float | None = None
    currency: str = "EUR"
    broker: str = ""
    external_id: str = ""


class PortfolioTransactionsResponse(BaseModel):
    transactions: list[PortfolioTransaction]


class PortfolioSellRequest(PortfolioDatedInput):
    booking_id: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    shares: float = Field(gt=0, allow_inf_nan=False)
    price: float = Field(gt=0, allow_inf_nan=False)
    date: str | None = None
    currency: str = "EUR"
    fees: float = Field(default=0, ge=0)
    tax: float = Field(default=0, ge=0)
    note: str = ""


class PortfolioSellResponse(BaseModel):
    ticker: str
    remaining_position: PortfolioPosition | None = None
    transaction: PortfolioTransaction
    cash_balance: float


class PortfolioCashFlow(BaseModel):
    id: str
    date: str
    amount: float
    flow_type: Literal["deposit", "withdrawal", "dividend", "interest", "tax", "fee", "other"] | str
    currency: str = "EUR"
    broker: str = ""
    note: str = ""


class PortfolioCashFlowRequest(PortfolioDatedInput):
    date: str | None = None
    amount: float = Field(gt=0, allow_inf_nan=False)
    flow_type: Literal["deposit", "withdrawal", "dividend", "interest", "tax", "fee", "other"]
    currency: str = "EUR"
    broker: str = ""
    note: str = ""


class PortfolioCashFlowResponse(BaseModel):
    cash_flow: PortfolioCashFlow
    cash_balance: float


class PortfolioCashFlowsResponse(BaseModel):
    cash_flows: list[PortfolioCashFlow]
    cash_balance: float


class PortfolioImportHistoryItem(BaseModel):
    id: str
    source: str
    file_name: str
    status: str
    rows_total: int
    rows_imported: int
    error_message: str = ""
    created_at: datetime
    finished_at: datetime | None = None


class PortfolioImportHistoryResponse(BaseModel):
    imports: list[PortfolioImportHistoryItem]


class PortfolioImportRow(FinancialInput):
    quote_currency: str = ""
    ticker: str
    name: str = ""
    shares: float
    entry_price: float
    current_price: float | None = None
    currency: str = "EUR"
    buy_date: str | None = None
    broker: str = ""
    account: str = ""
    note: str = ""
    warnings: list[str] = Field(default_factory=list)


class PortfolioImportRequest(BaseModel):
    source: str = "csv_positions"
    file_name: str = "positions.csv"
    content: str
    dry_run: bool = True
    replace_open_positions: bool = True


class PortfolioImportResponse(BaseModel):
    ok: bool
    dry_run: bool
    import_id: str | None = None
    rows_total: int
    rows_imported: int
    positions: list[PortfolioImportRow]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class TradeRepublicTickerCandidate(BaseModel):
    ticker: str
    name: str
    exchange: str = ""


class TradeRepublicIsinMappingItem(BaseModel):
    isin: str
    name: str
    asset_class: str
    ticker: str = ""
    source: Literal["manual", "saved", "static", "automatic", "missing"] = "missing"
    candidates: list[TradeRepublicTickerCandidate] = Field(default_factory=list)
    message: str = ""


class TradeRepublicSkippedPosition(BaseModel):
    isin: str
    name: str
    shares: float
    asset_class: str
    reason: str


class TradeRepublicTransactionImportRequest(BaseModel):
    file_name: str = "trade-republic-transactions.csv"
    content: str
    dry_run: bool = True
    replace_open_positions: bool = True
    isin_overrides: dict[str, str] = Field(default_factory=dict)


class TradeRepublicTransactionImportResponse(BaseModel):
    ok: bool
    dry_run: bool
    import_id: str | None = None
    rows_total: int
    rows_imported: int
    transactions_total: int
    cash_balance_estimate: float
    cash_balance_by_currency: dict[str, float] = Field(default_factory=dict)
    positions: list[PortfolioImportRow]
    mappings: list[TradeRepublicIsinMappingItem]
    skipped_positions: list[TradeRepublicSkippedPosition] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IsinMappingWrite(BaseModel):
    isin: str
    ticker: str


class IsinMappingPatchRequest(BaseModel):
    mappings: list[IsinMappingWrite]


class IsinMappingListResponse(BaseModel):
    mappings: list[TradeRepublicIsinMappingItem]


class PortfolioDay(BaseModel):
    date: str
    previous_dates: list[str]
    fetched_at: str | None = None
    provisional: bool = False
    amount: float | None = None
    percent: float | None = None
    previous_value: float | None = None
    flows: float | None = None
    contributions: dict[str, float] = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)
    carried: list[str] = Field(default_factory=list)


class PortfolioSnapshotResponse(BaseModel):
    day: PortfolioDay | None = None
    currency: str = "EUR"
    as_of: str
    total_value: float
    invested_value: float
    cash_balance: float
    cash_ratio_pct: float
    portfolio_atr_pct: float | None = None
    market_atr_pct: float | None = None
    beta_balancer: float | None = None
    max_depot_loss_abs: float | None = None
    max_depot_loss_available: bool = False
    max_depot_loss_pct: float | None
    stop_coverage_count: int = 0
    stop_coverage_total: int = 0
    stop_coverage_pct: float = 0.0
    data_quality_status: Literal["trusted", "limited", "blocked"] = "trusted"
    kpis: list[KpiCard]
    positions: list[PortfolioPosition]


class PortfolioCurvePoint(BaseModel):
    valuation_complete: bool = True
    missing_instruments: list[str] = Field(default_factory=list)
    redemption_receivables: list[str] = Field(default_factory=list)
    date: str
    depot_value: float | None
    positions_value: float | None
    cash: float | None
    portfolio_index: float | None
    portfolio_index_sma10: float | None = None
    portfolio_index_sma21: float | None = None
    sp500_index: float | None = None


class PortfolioCurveResponse(BaseModel):
    model: Literal["execution_history", "current_holdings", "unavailable"] = "unavailable"
    currency: str = "USD"
    complete_points: int = 0
    total_points: int = 0
    cash_flow_timing: str = "end_of_day"
    as_of: str
    source: Literal["database", "trade_republic_transactions", "missing"]
    data_status: Literal["fresh", "limited", "stale", "missing"]
    base_date: str | None = None
    message: str = ""
    points: list[PortfolioCurvePoint]


class BuyStrengthCheck(BaseModel):
    key: str
    label: str
    category: Literal["positive", "warning"]
    passed: bool
    tone: Literal["good", "neutral", "warning", "bad"]
    detail: str


class BuyStrengthSummaryItem(BaseModel):
    ticker: str
    name: str
    buy_date: str
    age_days: int
    window_days: int = 21
    latest_price_date: str | None = None
    data_status: Literal["fresh", "stale", "missing"] = "missing"
    pnl_pct: float | None = None
    current_price: float | None = None
    entry_price: float | None = None
    checks_passed: int
    checks_total: int
    warnings_active: int
    warnings_total: int
    status: Literal["stark", "ok", "watch", "risk", "missing"]
    status_label: str
    message: str


class BuyStrengthOverviewResponse(BaseModel):
    as_of: str
    window_days: int
    items: list[BuyStrengthSummaryItem]


class BuyStrengthAssessmentResponse(BaseModel):
    ticker: str
    name: str
    buy_date: str | None = None
    age_days: int | None = None
    window_days: int = 21
    source: Literal["database", "missing"]
    data_status: Literal["fresh", "stale", "missing"]
    status: Literal["stark", "ok", "watch", "risk", "missing"]
    status_label: str
    message: str
    entry_price: float | None = None
    current_price: float | None = None
    pnl_pct: float | None = None
    buy_day_low: float | None = None
    previous_day_low: float | None = None
    latest_close: float | None = None
    latest_price_date: str | None = None
    checks: list[BuyStrengthCheck] = Field(default_factory=list)
    warnings: list[BuyStrengthCheck] = Field(default_factory=list)


class PortfolioPositionSizeRequest(FinancialInput):
    available_cash: float | None = Field(default=None, ge=0)
    depot_value: float = Field(default=0, ge=0)
    risk_per_position_pct: float = Field(default=1.0, ge=0.1, le=5)
    target_risk_contribution: float = Field(default=0.20, ge=0.05, le=0.50)
    buy_price: float = Field(default=1.0, gt=0)
    stop_unit: Literal["pct", "usd"] = "pct"
    stop_amount: float | None = Field(default=None, gt=0)
    stop_pct: float = Field(default=7.0, ge=0.1, le=50)
    current_price: float | None = Field(default=None, gt=0)
    atr_pct: float | None = Field(default=None, ge=0)
    beta: float | None = Field(default=None, ge=0)
    market_atr_pct: float | None = Field(default=None, gt=0)


class PortfolioPositionSizeResponse(BaseModel):
    risk_budget: float
    risk_per_share: float
    stop_price: float
    max_shares_by_loss_budget: int
    max_position_value_by_loss_budget: float
    balancer_score: float | None = None
    max_weight_pct_by_balancer: float | None = None
    max_position_value_by_balancer: float | None = None
    max_shares_by_balancer: int | None = None
    recommended_max_shares: int
    recommended_position_value: float
    limiting_factor: Literal["purchasing_power", "loss_budget", "beta_balancer", "insufficient_data"]
    warnings: list[str] = Field(default_factory=list)


class TradeJournalImageSet(BaseModel):
    daily_chart: str = ""
    weekly_chart: str = ""


class TradeJournalDefaultsResponse(BaseModel):
    ticker: str
    entry_type: Literal["buy", "sell", "ex_post"]
    trade_date: str
    price: float | None = None
    shares: float | None = None
    open_buy_entry_id: str | None = None
    open_buy_price: float | None = None
    open_buy_date: str | None = None
    stop_price: float | None = None
    stop_distance_pct: float | None = None
    portfolio_snapshot: dict = Field(default_factory=dict)
    market_snapshot: dict = Field(default_factory=dict)


class TradeJournalEntryRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    entry_type: Literal["buy", "sell", "ex_post"]
    trade_date: date | None = None
    price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    shares: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    fees: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    tax: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    source_evidence: str = ""
    stop_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    linked_entry_id: str | None = None
    status: Literal["open", "closed", "draft"] | None = None
    basis_text: str = ""
    alternative_entry: bool = False
    alternative_entry_text: str = ""
    primary_reasons: str = ""
    sell_reason: str = ""
    close_with_related_buy: bool = False
    questionnaire: dict = Field(default_factory=dict)
    chart_images: TradeJournalImageSet = Field(default_factory=TradeJournalImageSet)


class TradeJournalEntrySummary(BaseModel):
    currency: str = "USD"
    realized_pnl: float | None = None
    source_transaction_id: str | None = None
    trade_group_id: str | None = None
    position_id: str | None = None
    instrument_name: str = ""
    isin: str = ""
    execution_at: str | None = None
    source: Literal["trade_republic", "manual", "unlinked"] = "unlinked"
    fees: float | None = None
    tax: float | None = None
    gross_amount: float | None = None
    net_amount: float | None = None
    context_status: Literal["archived", "reconstructed", "partial", "missing", "pending", "failed"] = "missing"
    context_label: str = "Fehlt"
    has_note: bool = False
    id: str
    ticker: str
    entry_type: Literal["buy", "sell", "ex_post"]
    status: Literal["open", "closed", "draft"]
    trade_date: str
    price: float | None = None
    shares: float | None = None
    realized_pnl_eur: float | None = None
    realized_pnl_pct: float | None = None
    linked_entry_id: str | None = None
    title: str
    summary: str
    created_at: str
    updated_at: str


class TradeJournalChartPoint(PriceBarPoint):
    sma10: float | None = None
    ema21: float | None = None
    sma50: float | None = None
    sma200: float | None = None


class TradeJournalChartMarker(BaseModel):
    entry_id: str = ""
    date: str
    entry_type: Literal["buy", "sell"]
    price: float | None = None
    currency: str = "EUR"
    shares: float | None = None
    selected: bool = False


class TradeJournalHistoricalChart(BaseModel):
    currency: str = "USD"
    execution_date: str
    assessment_as_of: str
    first_date: str | None = None
    last_date: str | None = None
    points: list[TradeJournalChartPoint] = Field(default_factory=list)
    markers: list[TradeJournalChartMarker] = Field(default_factory=list)


class TradeJournalEntryDetail(TradeJournalEntrySummary):
    executions: list[TradeJournalEntrySummary] = Field(default_factory=list)
    sell_assessment: dict = Field(default_factory=dict)
    historical_chart: TradeJournalHistoricalChart | None = None
    stop_price: float | None = None
    stop_distance_pct: float | None = None
    stop_deviation_pct: float | None = None
    basis_text: str = ""
    alternative_entry: bool = False
    alternative_entry_text: str = ""
    primary_reasons: str = ""
    sell_reason: str = ""
    questionnaire: dict = Field(default_factory=dict)
    stock_snapshot: dict = Field(default_factory=dict)
    market_snapshot: dict = Field(default_factory=dict)
    portfolio_snapshot: dict = Field(default_factory=dict)
    chart_images: TradeJournalImageSet = Field(default_factory=TradeJournalImageSet)


class TradeJournalEntriesResponse(BaseModel):
    ticker: str | None = None
    entries: list[TradeJournalEntrySummary]
    total: int = 0
    limit: int = 50
    offset: int = 0
    next_offset: int | None = None


class TradeJournalNoteRequest(BaseModel):
    basis_text: str = ""
    alternative_entry: bool = False
    alternative_entry_text: str = ""
    primary_reasons: str = ""
    sell_reason: str = ""
    questionnaire: dict = Field(default_factory=dict)
    chart_images: TradeJournalImageSet = Field(default_factory=TradeJournalImageSet)


class TradeJournalTradeSummary(BaseModel):
    initial_risk: float | None = None
    r_multiple: float | None = None
    setup_tag: str = "unknown"
    market_phase: str = "unknown"
    sector: str = "unknown"
    rule_deviation: str = "unknown"
    id: str
    ticker: str
    status: Literal["open", "closed", "partial"]
    first_entry_date: str
    last_exit_date: str | None = None
    currency: str
    execution_count: int
    buy_count: int
    sell_count: int
    bought_shares: float
    sold_shares: float
    remaining_shares: float
    invested_capital: float | None = None
    realized_pnl: float | None = None
    realized_pnl_pct: float | None = None
    context_status: Literal["archived", "reconstructed", "partial", "missing", "pending", "failed"] = "missing"
    has_review: bool = False
    executions: list[TradeJournalEntrySummary] = Field(default_factory=list)


class TradeJournalTradesResponse(BaseModel):
    trades: list[TradeJournalTradeSummary]
    total: int


class TradeJournalAnalyticsResponse(BaseModel):
    currency: str | None = None
    by_currency: list[dict] = Field(default_factory=list)
    groups: list[dict] = Field(default_factory=list)
    group_by: str = "setup"
    context: str = "all"
    notes: list[str] = Field(default_factory=list)
    closed_trades: int = 0
    net_result: float | None = 0
    winners: int = 0
    losers: int = 0
    hit_rate_pct: float | None = None
    average_win: float | None = None
    average_loss: float | None = None
    profit_factor: float | None = None
    excluded_incomplete: int = 0


class TradeJournalCoverageBlock(BaseModel):
    name: str
    minimum: str | None = None
    maximum: str | None = None
    rows: int = 0
    status: Literal["available", "partial", "missing"]


class TradeJournalCoverageResponse(BaseModel):
    generated_at: str
    blocks: list[TradeJournalCoverageBlock]


class TradeJournalEntryResponse(BaseModel):
    entry: TradeJournalEntryDetail


class SellRankingRow(BaseModel):
    ticker: str
    name: str
    pnl_pct: float
    health_score: float
    recommendation_pct: int
    status: Literal["Halten", "Beobachten", "Verkaufen"]
    reason: str


class SellRankingResponse(BaseModel):
    rows: list[SellRankingRow]


class SellMetricsResponse(BaseModel):
    ticker: str
    as_of: str
    current_price: float
    pnl_pct: float
    ema21: float
    sma50: float
    sma200: float
    atr14: float
    days_under_ema21: int
    distribution_days_25: int
    rs_trend: Literal["hoch", "seitwaerts", "runter"]


class SellSignal(BaseModel):
    id: str
    label: str
    contribution_percent: int
    severity: Literal["watch", "tranche", "killer"]


class SellEvaluateResponse(BaseModel):
    ticker: str
    recommendation_label: Literal["HALTEN", "TEILVERKAUF", "KOMPLETTVERKAUF"]
    sell_now_percent: int
    pending_status: Literal["halten", "in_bestaetigung", "snoozed", "scharf"]
    explanation_short: str
    signals: list[SellSignal]


JobStatus = Literal["queued", "running", "done", "failed", "skipped", "cancelled"]
JobType = Literal[
    "scan_chart_patterns",
    "archive_portfolio_prices",
    "smart_refresh_market_data",
    "bootstrap_market_data",
    "refresh_prices",
    "refresh_breadth",
    "refresh_relative_strength",
    "refresh_stock_assessments",
    "refresh_fundamentals",
    "refresh_earnings_calendar",
    "refresh_stock_detail",
    "refresh_universe",
    "rebuild_industry_groups",
    "refresh_industry_group_memberships",
    "refresh_industry_group_rs",
    "refresh_sec13f",
    "position_atr_monitor",
    "pushover_test",
    "yahoo_symbol_diagnostics",
    "yahoo_symbol_rescue",
    "backfill_trade_journal_contexts",
]


class Job(BaseModel):
    job_id: str
    celery_task_id: str = ""
    job_type: JobType | str
    status: JobStatus
    progress: int = Field(ge=0, le=100)
    current_step: str
    message: str = ""
    error_message: str = ""
    requested_by: str
    payload: dict = Field(default_factory=dict)
    created_at: datetime
    requested_at: datetime
    started_at: datetime | None = None
    heartbeat_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
    result: dict = Field(default_factory=dict)


class JobListResponse(BaseModel):
    jobs: list[Job]


class JobDetailResponse(BaseModel):
    job: Job


class JobCreateRequest(BaseModel):
    type: JobType
    payload: dict = Field(default_factory=dict)
    requested_by: str = "api"


class JobCreateResponse(BaseModel):
    job: Job


class JobCancelResponse(BaseModel):
    job: Job
    cancelled: bool


class DataDiagnosticIssue(BaseModel):
    key: str
    label: str
    severity: Literal["info", "warning", "critical"]
    detail: str
    tickers: list[str] = Field(default_factory=list)
    action_label: str = ""
    job_type: JobType | None = None
    job_payload: dict = Field(default_factory=dict)
    category: Literal["freshness", "price", "fundamental", "mapping", "portfolio", "corporate_action", "system"] = "system"
    blocks_decisions: bool = False


class DataQualityEvent(BaseModel):
    ticker: str
    event_type: Literal["split_candidate", "dividend_candidate", "ticker_mapping"]
    event_date: str = ""
    label: str
    detail: str
    severity: Literal["info", "warning", "critical"] = "info"


class DataDiagnosticsResponse(BaseModel):
    as_of: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    health_tone: Literal["good", "neutral", "warning", "bad"]
    decision_status: Literal["trusted", "limited", "blocked"] = "trusted"
    summary: str
    open_positions_count: int = 0
    price_cache_tickers_count: int = 0
    missing_price_count: int = 0
    stale_price_count: int = 0
    missing_yahoo_symbol_count: int = 0
    isin_mappings_count: int = 0
    stop_coverage_count: int = 0
    stop_coverage_total: int = 0
    stop_coverage_pct: float = 0.0
    missing_fundamentals_count: int = 0
    missing_risk_metrics_count: int = 0
    implausible_position_count: int = 0
    freshness: list[ServiceFreshness] = Field(default_factory=list)
    corporate_events: list[DataQualityEvent] = Field(default_factory=list)
    issues: list[DataDiagnosticIssue] = Field(default_factory=list)


class PushoverDeliveryLogItem(BaseModel):
    timestamp: datetime
    ticker: str = ""
    status: Literal["sent", "failed", "skipped", "queued", "digest", "suppressed", "disabled"]
    detail: str = ""
    kind: str = ""
    alert_id: str = ""
    message: str = ""
    title: str = ""
    priority: int = 0
    distance_atr: float | None = None
    threshold_atr: float | None = None
    reference_label: str = ""


class PushoverDeliveryLogResponse(BaseModel):
    entries: list[PushoverDeliveryLogItem] = Field(default_factory=list)


class StockSearchItem(BaseModel):
    ticker: str
    name: str = ""
    yahoo_symbol: str = ""
    exchange: str = ""


class StockSearchResponse(BaseModel):
    query: str
    rows: list[StockSearchItem] = Field(default_factory=list)


class StockSignalChange(BaseModel):
    # Presence/absence and market impact are separate: lost strength is adverse.
    kind: Literal["new", "resolved", "unchanged"]
    source: Literal["rule", "chart_signal"]
    effect: Literal["improvement", "deterioration", "neutral"]
    category: str
    label: str
    detail: str = ""


class StockSignalChangesResponse(BaseModel):
    ticker: str
    current_as_of: str
    previous_as_of: str = ""
    changes: list[StockSignalChange] = Field(default_factory=list)


class WorkspaceState(BaseModel):
    source: Literal["database", "default"]
    updated_at: datetime | None = None
    watchlist: list[str] = Field(default_factory=list)
    todos: str = ""
    recent_tickers: list[str] = Field(default_factory=list)


class WorkspacePatch(BaseModel):
    watchlist: list[str] | None = None
    todos: str | None = None
    recent_tickers: list[str] | None = None


class WorkspaceTickerRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)


class SetupStep(BaseModel):
    key: Literal[
        "system",
        "portfolio",
        "prices",
        "market_breadth",
        "relative_strength",
        "institutional_13f",
        "atr_monitor",
    ]
    label: str
    status: Literal["complete", "pending", "running", "warning", "blocked", "error"]
    detail: str
    action_label: str = ""
    href: str = ""
    job_type: JobType | None = None
    job_payload: dict = Field(default_factory=dict)
    latest_job: Job | None = None


class SetupStatusResponse(BaseModel):
    as_of: datetime
    status: Literal["ready", "needs_action", "running", "blocked"]
    summary: str
    next_step_key: str = ""
    steps: list[SetupStep]


ASSESSMENT_SCORE_WEIGHT_KEYS = {
    "overall": {"technical", "fundamental", "chart", "moving_average"},
    "technical": {"k4_rs_leadership", "k13_rs_dynamics", "rs_rating", "high_position", "up_down_volume", "cmf"},
    "fundamental": {"fundamental_core", "k9_eps_sales_alignment"},
    "chart": {"price_action_core", "k35_down_week_quality", "k38_hh_hl_good_close"},
    "moving_average": {"price_above_200_sma", "price_above_50_sma", "price_above_21_ema", "price_above_10_sma", "ma_order", "persistence", "slope"},
}


class AssessmentScoreWeights(BaseModel):
    overall: dict[str, float]
    technical: dict[str, float]
    fundamental: dict[str, float]
    chart: dict[str, float]
    moving_average: dict[str, float]

    @field_validator("overall", "technical", "fundamental", "chart", "moving_average")
    @classmethod
    def validate_weight_group(cls, value: dict[str, float], info) -> dict[str, float]:
        expected = ASSESSMENT_SCORE_WEIGHT_KEYS[info.field_name]
        if set(value) != expected:
            raise ValueError(f"Gewichte für {info.field_name} müssen exakt diese Schlüssel enthalten: {sorted(expected)}")
        if any(weight < 0 or weight > 100 for weight in value.values()):
            raise ValueError("Score-Gewichte müssen zwischen 0 und 100 Prozent liegen.")
        if sum(value.values()) <= 0:
            raise ValueError("Mindestens ein Gewicht je Score muss größer als null sein.")
        return value


class AppSettings(BaseModel):
    calculation_refresh: dict = Field(default_factory=dict)
    atr_threshold: float
    risk_per_position_pct: float = 1.0
    target_risk_contribution: float = 0.20
    max_depot_loss_lower_pct: float = 4.0
    max_depot_loss_upper_pct: float = 8.0
    position_monitor_enabled: bool
    position_monitor_interval_minutes: int
    position_monitor_threshold_atr: float = 1.5
    position_monitor_atr_period: int = 14
    position_monitor_lookback_days: int = 420
    position_monitor_cooldown_hours: int = 18
    position_monitor_reference: Literal["high_since_buy", "close_since_buy", "entry_price", "previous_close"] = "previous_close"
    position_monitor_ma_alerts_enabled: bool = True
    position_monitor_assessment_alerts_enabled: bool = True
    position_monitor_assessment_interval_minutes: int = 15
    notification_preferences: NotificationPreferences = Field(default_factory=NotificationPreferences)
    pushover_enabled: bool = False
    pushover_configured: bool = False
    rs_rating_source: Literal["csv_latest", "computed"]
    data_jobs_enabled: bool
    market_ampel_logic: Literal["current", "ibd"] = "ibd"
    assessment_score_weights: AssessmentScoreWeights
    sell_rule_setup: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_notification_thresholds(self):
        rule = self.notification_preferences.atr
        if rule.escalation_enabled and rule.escalation_atr <= self.position_monitor_threshold_atr:
            raise ValueError("Die ATR-Eskalation muss über der ersten Warnschwelle liegen.")
        if rule.repeat == "recovery" and rule.recovery_atr >= self.position_monitor_threshold_atr:
            raise ValueError("Die ATR-Erholungsschwelle muss unter der Warnschwelle liegen.")
        return self

    @field_validator("sell_rule_setup")
    @classmethod
    def validate_sell_rule_setup(cls, value: dict) -> dict:
        from app.domain.sell.rules import validate_sell_setup_payload
        return validate_sell_setup_payload(value)


class SettingsPatch(BaseModel):
    atr_threshold: float | None = None
    risk_per_position_pct: float | None = None
    target_risk_contribution: float | None = None
    max_depot_loss_lower_pct: float | None = None
    max_depot_loss_upper_pct: float | None = None
    position_monitor_enabled: bool | None = None
    position_monitor_interval_minutes: int | None = None
    position_monitor_threshold_atr: float | None = None
    position_monitor_atr_period: int | None = None
    position_monitor_lookback_days: int | None = None
    position_monitor_cooldown_hours: int | None = None
    position_monitor_reference: Literal["high_since_buy", "close_since_buy", "entry_price", "previous_close"] | None = None
    position_monitor_ma_alerts_enabled: bool | None = None
    position_monitor_assessment_alerts_enabled: bool | None = None
    position_monitor_assessment_interval_minutes: int | None = None
    notification_preferences: NotificationPreferences | None = None
    pushover_enabled: bool | None = None
    rs_rating_source: Literal["csv_latest", "computed"] | None = None
    data_jobs_enabled: bool | None = None
    market_ampel_logic: Literal["current", "ibd"] | None = None
    assessment_score_weights: AssessmentScoreWeights | None = None
    sell_rule_setup: dict | None = None

    @field_validator("sell_rule_setup")
    @classmethod
    def validate_sell_rule_setup(cls, value: dict | None) -> dict | None:
        if value is None:
            return None
        from app.domain.sell.rules import validate_sell_setup_payload
        return validate_sell_setup_payload(value)



class RuntimeConfigItem(BaseModel):
    key: str
    label: str
    category: Literal["external_api", "notifications", "database", "security", "deployment"]
    description: str
    configured: bool
    source: Literal["database", "environment", "missing", "bootstrap_only"]
    secret: bool = True
    editable: bool = False
    restart_required: bool = False
    runtime_applied: bool = False
    placeholder: str = ""
    value_preview: str = ""


class RuntimeConfigResponse(BaseModel):
    items: list[RuntimeConfigItem]
    editable_keys: list[str]
    bootstrap_keys: list[str]
    note: str


class RuntimeConfigPatch(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)
    clear_keys: list[str] = Field(default_factory=list)


class RuntimeConfigTestRequest(BaseModel):
    key: str
    value: str | None = None


class RuntimeConfigTestResponse(BaseModel):
    key: str
    ok: bool
    status: Literal["ok", "missing", "invalid", "failed", "unsupported"]
    detail: str
    checked_at: datetime
    restart_required: bool = False


DatabaseTarget = Literal["local", "neon"]


class DatabaseTargetResponse(BaseModel):
    target: DatabaseTarget
    running_target: DatabaseTarget
    restart_required: bool
    neon_configured: bool
    neon_value_preview: str = ""
    local_value_preview: str = ""
    active_value_preview: str = ""
    message: str


class DatabaseTargetSwitchRequest(BaseModel):
    target: DatabaseTarget


class RuntimeServicesRestartResponse(BaseModel):
    ok: bool
    status: Literal["scheduled", "disabled", "failed"]
    detail: str
    services: list[str] = Field(default_factory=list)
    started_at: datetime
