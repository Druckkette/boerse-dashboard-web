import { withApiSlot } from "@/lib/beta/request-limiter";
import type { PatternConfig, PatternParameters, PatternResults, PatternChart } from "@/lib/types/chart-analysis";
import type { StockNews } from "@/lib/types/news";
import type { PortfolioAnalysis, SavedView, ResearchResults, StockProvenance, ScoreHistory } from "@/lib/types/analysis";
import type {
  AppSettings,
  Breadth,
  BuyStrengthAssessment,
  BuyStrengthOverview,
  DataDiagnostics,
  DatabaseTargetResponse,
  DatabaseTargetSwitchRequest,
  Freshness,
  Job,
  JobType,
  MarketAmpel,
  MarketBreadthOverview,
  MarketContextScores,
  MarketDeepAnalysis,
  MarketDiagnostics,
  MarketOverview,
  Institutional13FTrend,
  IndustryGroupDetail,
  IndustryGroupRankings,
  IndustryGroupRsDiagnostics,
  IndustryGroupStockContext,
  IsinMappingListResponse,
  IsinMappingPatchRequest,
  PriceHistory,
  PriceRange,
  PriceRefresh,
  PortfolioCashFlow,
  PortfolioCashFlowRequest,
  PortfolioAfterHours,
  PortfolioCurve,
  PortfolioImportHistoryItem,
  PortfolioImportRequest,
  PortfolioImportResponse,
  PortfolioPosition,
  PortfolioPositionSizeRequest,
  PortfolioPositionSizeResult,
  PortfolioPositionWriteRequest,
  PortfolioSellRequest,
  PortfolioSnapshot,
  PushoverDeliveryLog,
  PortfolioTransaction,
  RsRatingDetail,
  RsRatingRanking,
  Sec13FMappingReview,
  Sec13FMappingUpdate,
  RuntimeConfig,
  RuntimeConfigPatch,
  RuntimeConfigTestRequest,
  RuntimeConfigTestResponse,
  RuntimeServicesRestartResponse,
  SectorRanking,
  SellDiagnostics,
  StockAssessment,
  StockAssessmentCompare,
  StockAssessmentRanking,
  StockScreening,
  TopDailyStockResponse,
  StockSearchResponse,
  StockSignalChanges,
  StockFundamentals,
  StockFundamentalsUpdate,
  SellEvaluation,
  SellManualInput,
  SellMetrics,
  SellPostMortemNote,
  SellPostMortemNoteRequest,
  SellRankingResponse,
  SetupStatus,
  SystemReadiness,
  TrancheLogEntry,
  TradeRepublicTransactionImportRequest,
  TradeRepublicTransactionImportResponse,
  TradeJournalDefaults,
  TradeJournalEntriesResponse,
  TradeJournalEntryRequest,
  TradeJournalNoteRequest,
  TradeJournalEntryResponse,
  TradeJournalEntryType,
  TradeJournalFilters,
  TradeJournalTradesResponse,
  TradeJournalAnalytics,
  UniverseStatus,
  UniverseSymbolMappingReview,
  UniverseSymbolMappingUpdate,
  Volatility,
  WorkspacePatch,
  WorkspaceState,
  HomeDashboard
} from "@/lib/types/api";

export type BetaRefresh = { job_id?: string; capability?: string; ticker: string; status: string; progress?: number; finished: boolean; fresh?: boolean; joined?: boolean; error?: string | null };

export type BetaSellPreview = {
  metrics: Pick<SellMetrics, "ticker" | "as_of" | "current_price" | "pnl_pct"> & {
    raw_payload: Pick<SellMetrics["raw_payload"], "ticker" | "buy_date" | "buy_price" | "currency">;
  };
  evaluation: Pick<SellEvaluation, "display_label" | "explanation_short" | "emergency_features" | "offensive_features" | "defensive_features">;
};

function getApiBaseUrl() {
  const page = typeof window === "undefined" ? "" : window.location.pathname;
  return page === "/admin" || page.startsWith("/admin/") ? "/api/v1/admin" : "/api/v1";
}

export async function workspaceRequest<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await safeFetch(`/desk${path}`, { method, headers: { "Content-Type": "application/json" }, cache: "no-store", body: body === undefined ? undefined : JSON.stringify(body) });
  if (!response.ok) throw new Error(await errorMessage(response));
  return response.json() as Promise<T>;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await safeFetch(path, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store"
  });
  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }
  return response.json() as Promise<T>;
}

async function patchJson<T>(path: string, body: unknown): Promise<T> {
  const response = await safeFetch(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }
  return response.json() as Promise<T>;
}

async function deleteJson<T>(path: string): Promise<T> {
  const response = await safeFetch(path, {
    method: "DELETE",
    headers: { "Content-Type": "application/json" }
  });
  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }
  return response.json() as Promise<T>;
}

async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await safeFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }
  return response.json() as Promise<T>;
}

function safeFetch(path: string, init: RequestInit): Promise<Response> {
  // Navigation can change the active scope while a request waits for a slot.
  const url = `${getApiBaseUrl()}${path}`;
  const member = typeof document === "undefined" ? undefined : document.documentElement.dataset.member;
  return withApiSlot(() => performFetch(url, init, member));
}

async function performFetch(url: string, init: RequestInit, member?: string): Promise<Response> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 45_000);
  try {
    const headers = new Headers(init.headers);
    if (member) headers.set("x-member-context",member);
    const response = await fetch(url, { ...init, headers, signal: init.signal ?? controller.signal });
    if (member && response.status===401) location.replace("/");
    return response;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error(`API-Zeitlimit nach 45 Sekunden. Der Dienst antwortet zu langsam. Pfad: ${url}`);
    }
    const detail = error instanceof Error ? error.message : String(error);
    throw new Error(
      `API-Netzwerkfehler: ${detail}. Prüfe, ob Frontend-Proxy und FastAPI-Backend erreichbar sind. Pfad: ${url}`
    );
  } finally {
    clearTimeout(timeout);
  }
}

async function errorMessage(response: Response) {
  const fallback = `API request failed: ${response.status} ${response.statusText}`;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return fallback;

  try {
    const payload = (await response.json()) as {
      detail?: unknown;
      hint?: unknown;
      target_origin?: unknown;
      error?: unknown;
    };
    const detail = typeof payload.detail === "string" ? payload.detail : fallback;
    const hint = typeof payload.hint === "string" ? ` Hinweis: ${payload.hint}` : "";
    const target = typeof payload.target_origin === "string" ? ` Ziel: ${payload.target_origin}.` : "";
    const error = typeof payload.error === "string" ? ` Fehler: ${payload.error}` : "";
    return `${detail}.${target}${hint}${error}`;
  } catch {
    return fallback;
  }
}

export const api = {
  stockNews: (ticker: string) => getJson<StockNews>(`/stocks/${encodeURIComponent(ticker)}/news`),
  chartPatternConfig: () => getJson<PatternConfig>("/chart-analysis/config"),
  chartPatternResults: (params = "") => getJson<PatternResults>(`/chart-analysis/results?${params}`),
  chartPatternChart: (ticker: string, asOf = "") => getJson<PatternChart>(`/chart-analysis/${encodeURIComponent(ticker)}${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ""}`),
  saveChartPatternConfig: async (parameters: PatternParameters) => {
    const response = await safeFetch("/chart-analysis/config", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(parameters) });
    if (!response.ok) throw new Error(await errorMessage(response));
    return response.json() as Promise<PatternConfig>;
  },
  researchResults: () => getJson<ResearchResults>("/insights/research"),
  stockProvenance: (ticker: string) => getJson<StockProvenance>(`/stocks/${encodeURIComponent(ticker)}/provenance`),
  stockScoreHistory: (ticker: string) => getJson<ScoreHistory>(`/stocks/${encodeURIComponent(ticker)}/score-history`),
  weightPreview: (weights: Record<string, number>) => postJson<{ rows: { ticker: string; name: string; current_score: number; alternative_score: number | null; coverage: number; rank: number; previous_rank: number; rank_change: number }[]; count: number; excluded: number; note: string }>("/stocks/assessment/weight-preview", { weights }),
  portfolioAnalysis: (params: string) => getJson<PortfolioAnalysis>(`/portfolio/analysis?${params}`),
  savedViews: () => getJson<{ items: SavedView[] }>("/workspace/views"),
  saveView: (body: { name: string; scope: string; state: string; version: number }) => postJson<{ items: SavedView[] }>("/workspace/views", body),
  deleteView: (id: string) => deleteJson<{ items: SavedView[] }>(`/workspace/views/${encodeURIComponent(id)}`),
  home: () => getJson<HomeDashboard>("/home"),
  betaHome: () => getJson<Pick<HomeDashboard, "market" | "opportunities" | "industry_groups" | "industry_groups_as_of" | "generated_at">>("/beta/home"),
  betaFreshness: (ticker: string) => getJson<{ ticker: string; fresh: boolean; refresh_needed?: boolean; as_of: string }>(`/beta/stocks/${encodeURIComponent(ticker)}/freshness`),
  betaRefresh: (ticker: string, mode: "auto" | "manual") => postJson<BetaRefresh>(`/beta/stocks/${encodeURIComponent(ticker)}/refresh`, { mode }),
  betaRefreshStatus: async (job: BetaRefresh): Promise<BetaRefresh> => {
    const response = await safeFetch(`/beta/stock-refresh/${encodeURIComponent(job.job_id!)}/status`, { headers: { "x-beta-capability": job.capability || "" }, cache: "no-store" });
    if (!response.ok) throw new Error(await errorMessage(response));
    return response.json();
  },
  betaSellPreview: (body: { ticker: string; buy_price: number; buy_date: string; currency: string }) =>
    postJson<BetaSellPreview>("/beta/sell/preview", body),
  marketOverview: (ticker = "^GSPC") =>
    getJson<MarketOverview>(`/market/overview?ticker=${encodeURIComponent(ticker)}`),
  marketAmpel: (ticker = "SPY", days = 90) =>
    getJson<MarketAmpel>(`/market/ampel?ticker=${encodeURIComponent(ticker)}&days=${days}`),
  marketBreadth: () => getJson<Breadth>("/market/breadth"),
  marketContextScores: (ticker: string, asOf: string) =>
    getJson<MarketContextScores>(`/market/context-scores?ticker=${encodeURIComponent(ticker)}&as_of=${encodeURIComponent(asOf)}`),
  marketBreadthOverview: (limit = 260, ticker = "^GSPC") =>
    getJson<MarketBreadthOverview>(`/market/breadth-overview?limit=${limit}&ticker=${encodeURIComponent(ticker)}`),
  marketDeepAnalysis: (limit = 260, ticker = "^GSPC") =>
    getJson<MarketDeepAnalysis>(`/market/deep-analysis?limit=${limit}&ticker=${encodeURIComponent(ticker)}`),
  marketVolatility: () => getJson<Volatility>("/market/volatility"),
  marketDiagnostics: (ticker = "^GSPC") =>
    getJson<MarketDiagnostics>(`/market/diagnostics?ticker=${encodeURIComponent(ticker)}`),
  marketUniverse: () => getJson<UniverseStatus>("/market/universe"),
  marketUniverseMappings: (limit = 500) =>
    getJson<UniverseSymbolMappingReview>(`/market/universe/mappings?limit=${limit}`),
  patchMarketUniverseMapping: (body: UniverseSymbolMappingUpdate) =>
    patchJson<UniverseSymbolMappingReview>("/market/universe/mappings", body),
  marketSectors: (mode: "daily" | "weekly" = "daily", periods = 15) =>
    getJson<SectorRanking>(`/market/sectors?mode=${mode}&periods=${periods}`),
  industryGroupRankings: (params = "") =>
    getJson<IndustryGroupRankings>(`/industry-groups/rs/rankings${params ? `?${params}` : ""}`),
  industryGroupDetail: (groupCode: string) =>
    getJson<IndustryGroupDetail>(`/industry-groups/rs/${encodeURIComponent(groupCode)}`),
  industryGroupStockContext: (ticker: string) =>
    getJson<IndustryGroupStockContext>(`/industry-groups/stock-context/${encodeURIComponent(ticker)}`),
  industryGroupRsDiagnostics: () =>
    getJson<IndustryGroupRsDiagnostics>("/industry-groups/rs/diagnostics"),
  freshness: () => getJson<Freshness>("/freshness"),
  operations: () => getJson<{ generated_at: string; completed_session: string; monitor_queue?: { status: string; consumers: string[] }; monitor_last_success: string | null; queued: number; oldest_queue_seconds: number | null; assessments: { total: number; current: number; oldest_session: string | null }; position_quotes: { ticker: string; as_of: string | null; current: boolean }[]; active: { type: string; heartbeat_at: string | null; stale: boolean }[]; provider_usage: Record<string, number>; backup: { checked_at?: string; check?: string; sha256?: string; restore_tested_at?: string } | null; notes: string[] }>("/operations"),
  readiness: () => getJson<SystemReadiness>("/readiness"),
  setupStatus: () => getJson<SetupStatus>("/setup/status"),
  stockPrices: (ticker: string, range: PriceRange = "1y") =>
    getJson<PriceHistory>(`/stocks/${ticker}/prices?range=${range}`),
  refreshStockPrices: (ticker: string, range: PriceRange = "1y") =>
    postJson<PriceRefresh>(
      `/stocks/${encodeURIComponent(ticker)}/prices/refresh?range=${range}&fetch_range=2y&incremental=true&timeout=15`
    ),
  rsRanking: (limit = 100) => getJson<RsRatingRanking>(`/stocks/ratings/rs?limit=${limit}`),
  stockRs: (ticker: string) => getJson<RsRatingDetail>(`/stocks/${ticker}/rs`),
  stockAssessment: (ticker: string) => getJson<StockAssessment>(`/stocks/${ticker}/assessment`),
  stockScreening: (params = "") => getJson<StockScreening>("/stocks/screening?" + params),
  topDailyStocks: () => getJson<TopDailyStockResponse>("/stocks/top-daily"),
  exportStockScreening: async (params: string) => {
    const response = await safeFetch("/stocks/screening/export?" + params, { cache: "no-store" });
    if (!response.ok) throw new Error(await errorMessage(response));
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "aktien-bestenliste.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  stockSearch: (query: string, limit = 8) =>
    getJson<StockSearchResponse>(`/stocks/search?q=${encodeURIComponent(query)}&limit=${limit}`),
  stockSignalChanges: (ticker: string) => getJson<StockSignalChanges>(`/stocks/${ticker}/changes`),
  stockAssessmentCompare: (tickers: string[], limit = 12) =>
    getJson<StockAssessmentCompare>(`/stocks/assessment/compare?tickers=${encodeURIComponent(tickers.join(","))}&limit=${limit}`),
  stockAssessmentRanking: (limit = 50) => getJson<StockAssessmentRanking>(`/stocks/assessment/ranking?limit=${limit}`),
  stockFundamentals: (ticker: string) => getJson<StockFundamentals>(`/stocks/${ticker}/fundamentals`),
  updateStockFundamentals: (ticker: string, body: StockFundamentalsUpdate) =>
    patchJson<StockFundamentals>(`/stocks/${ticker}/fundamentals`, body),
  stockInstitutional13F: (ticker: string) => getJson<Institutional13FTrend>(`/stocks/${ticker}/institutional/13f`),
  sec13FMappingReview: (limit = 500) =>
    getJson<Sec13FMappingReview>(`/stocks/institutional/13f/mappings?limit=${limit}`),
  updateSec13FMapping: (body: Sec13FMappingUpdate) =>
    patchJson<Sec13FMappingReview>("/stocks/institutional/13f/mappings", body),
  portfolioPositions: async () => {
    const payload = await getJson<{ positions: PortfolioPosition[] }>("/portfolio/positions");
    return payload.positions;
  },
  portfolioSnapshot: () => getJson<PortfolioSnapshot>("/portfolio/snapshot"),
  portfolioAfterHours: () => postJson<PortfolioAfterHours>("/portfolio/after-hours", {}),
  portfolioCurve: (options?: { days?: number; startDate?: string; model?: "auto" | "execution_history" | "current_holdings" }) => {
    const params = new URLSearchParams();
    if (options?.days) params.set("days", String(options.days));
    if (options?.startDate) params.set("start_date", options.startDate);
    if (options?.model) params.set("model", options.model);
    const query = params.toString();
    return getJson<PortfolioCurve>(`/portfolio/curve${query ? `?${query}` : ""}`);
  },
  portfolioBuyStrength: (options?: { weeks?: number }) => {
    const params = new URLSearchParams();
    if (options?.weeks) params.set("weeks", String(options.weeks));
    const query = params.toString();
    return getJson<BuyStrengthOverview>(`/portfolio/buy-strength${query ? `?${query}` : ""}`);
  },
  portfolioBuyStrengthDetail: (ticker: string, options?: { weeks?: number }) => {
    const params = new URLSearchParams();
    if (options?.weeks) params.set("weeks", String(options.weeks));
    const query = params.toString();
    return getJson<BuyStrengthAssessment>(`/portfolio/buy-strength/${encodeURIComponent(ticker)}${query ? `?${query}` : ""}`);
  },
  portfolioPositionSize: (body: PortfolioPositionSizeRequest) =>
    postJson<PortfolioPositionSizeResult>("/portfolio/position-size", body),
  upsertPortfolioPosition: async (body: PortfolioPositionWriteRequest) => {
    const payload = await postJson<{ position: PortfolioPosition }>("/portfolio/positions", body);
    return payload.position;
  },
  updatePortfolioStop: async (ticker: string, stopPrice: number | null, currency?: string) => {
    const payload = await patchJson<{ position: PortfolioPosition }>(
      `/portfolio/positions/${encodeURIComponent(ticker)}/stop`,
      { stop_price: stopPrice, currency }
    );
    return payload.position;
  },
  deletePortfolioPosition: (ticker: string) =>
    safeFetch(`/portfolio/positions/${ticker}`, { method: "DELETE" }).then((response) => {
      if (!response.ok) throw new Error(`API request failed: ${response.status} ${response.statusText}`);
      return response.json() as Promise<{ ticker: string; closed: boolean }>;
    }),
  sellPortfolioPosition: async (ticker: string, body: PortfolioSellRequest) => {
    const payload = await postJson<{
      ticker: string;
      remaining_position?: PortfolioPosition | null;
      transaction: PortfolioTransaction;
      cash_balance: number;
    }>(`/portfolio/positions/${ticker}/sell`, body);
    return payload;
  },
  portfolioTransactions: async (limit = 250) => {
    const payload = await getJson<{ transactions: PortfolioTransaction[] }>(`/portfolio/transactions?limit=${limit}`);
    return payload.transactions;
  },
  portfolioCashFlows: () =>
    getJson<{ cash_flows: PortfolioCashFlow[]; cash_balance: number }>("/portfolio/cash-flows"),
  createPortfolioCashFlow: (body: PortfolioCashFlowRequest) =>
    postJson<{ cash_flow: PortfolioCashFlow; cash_balance: number }>("/portfolio/cash-flows", body),
  portfolioImportHistory: async (limit = 100) => {
    const payload = await getJson<{ imports: PortfolioImportHistoryItem[] }>(`/portfolio/imports?limit=${limit}`);
    return payload.imports;
  },
  isinMappings: () => getJson<IsinMappingListResponse>("/portfolio/isin-mappings"),
  patchIsinMappings: (body: IsinMappingPatchRequest) =>
    patchJson<IsinMappingListResponse>("/portfolio/isin-mappings", body),
  importPortfolioPositions: (body: PortfolioImportRequest) =>
    postJson<PortfolioImportResponse>("/portfolio/imports/positions", body),
  importTradeRepublicTransactions: (body: TradeRepublicTransactionImportRequest) =>
    postJson<TradeRepublicTransactionImportResponse>("/portfolio/imports/tr-transactions", body),
  sellPreview: (body: { ticker: string; buy_price: number; buy_date: string; currency: string }) =>
    postJson<{ metrics: SellMetrics; evaluation: SellEvaluation }>("/sell/preview", body),
  sellRanking: () => getJson<SellRankingResponse>("/sell/positions/ranking"),
  sellMetrics: (ticker: string) => getJson<SellMetrics>(`/sell/${ticker}/metrics`),
  sellEvaluation: (ticker: string) => postJson<SellEvaluation>(`/sell/${ticker}/evaluate`),
  sellDiagnostics: (ticker: string) => getJson<SellDiagnostics>(`/sell/${ticker}/diagnostics`),
  sellPostMortemNotes: (ticker: string) => getJson<SellPostMortemNote[]>(`/sell/${ticker}/post-mortem`),
  saveSellPostMortemNote: (ticker: string, body: SellPostMortemNoteRequest) =>
    postJson<{ note: SellPostMortemNote; notes: SellPostMortemNote[] }>(`/sell/${ticker}/post-mortem`, body),
  sellManual: async (ticker: string) => {
    const payload = await getJson<{ manual: SellManualInput }>(`/sell/${ticker}/manual`);
    return payload.manual;
  },
  patchSellManual: async (ticker: string, body: SellManualInput) => {
    const payload = await patchJson<{ manual: SellManualInput }>(`/sell/${ticker}/manual`, body);
    return payload.manual;
  },
  createSellTranche: (ticker: string, body: Pick<TrancheLogEntry, "ticker" | "pct" | "reason">) =>
    postJson<{ entry: TrancheLogEntry; tranche_log: TrancheLogEntry[] }>(`/sell/${ticker}/tranches`, body),
  snoozeSellSignal: (ticker: string, body: { snoozed_pct: number; days: number }) =>
    postJson<{ state: { snoozed_until: string; snoozed_pct: number } }>(`/sell/${ticker}/snooze`, body),
  qualityOverview: () => getJson<{at:string; comparison?:{checked?:string;statuses?:Record<string,string>;bars?:{date:string;ticker:string;close:number;previous:number|null;close_matches:boolean}[]}; usage:Record<string,number>; alpaca:boolean; sources:{unavailable?:boolean; alpha_configured:boolean; fmp_configured:boolean; pauses:Record<string,string>; budgets:Record<string,number>};items:{coverage?:string;listed?:string|null;outside?:boolean;technical?:boolean;pause?:string|null;symbol:string;group:string;detail:string;reason:string;effect:string;warning:string;checked:string|null;due:string|null;held:boolean;watched:boolean;last:string|null;observations:number|null}[]}>("/jobs/quality"),
  reportWork: () => getJson<{ generated_at: string; due_count: number; oldest_due_at: string | null; next_due_at: string | null; groups: { group: string; status: string; reason_code: string; count: number; due_count: number; checked_24h: number; next_due_at: string | null }[]; active: { ticker: string; group: string; lease_until: string | null }[]; provider_usage: Record<string, number>; sources?: { submissions?: string; unavailable?: boolean; scan: { ok?: boolean; checked_at?: string; latest?: string; expected?: string; mapped?: number; universe?: number; ambiguous?: string[] }; fmp_configured: boolean; alpha_configured: boolean; pauses: Record<string,string>; budgets: { fmp: number; alpha: number } }; sec_bulk_cache: { available?: boolean; fetched_at?: string; bytes?: number; error?: string } }>("/jobs/report-work"),
  reportMissingCsvUrl: () => `${getApiBaseUrl()}/jobs/report-work/missing.csv`,
  jobProgress: async (jobId: string) => {
    const payload = await getJson<{ job: Job }>(`/jobs/${jobId}?compact=true`);
    return payload.job;
  },
  jobs: async () => {
    const payload = await getJson<{ jobs: Job[] }>("/jobs");
    return payload.jobs;
  },
  job: async (jobId: string) => {
    const payload = await getJson<{ job: Job }>(`/jobs/${jobId}`);
    return payload.job;
  },
  startJob: async (body: { type: JobType; payload?: Record<string, unknown> }) => {
    const payload = await postJson<{ job: Job }>("/jobs", {
      type: body.type,
      payload: body.payload ?? {}
    });
    return payload.job;
  },
  cancelJob: async (jobId: string) => {
    const payload = await postJson<{ job: Job; cancelled: boolean }>(`/jobs/${jobId}/cancel`);
    return payload;
  },
  settings: () => getJson<AppSettings>("/settings"),
  runtimeConfig: () => getJson<RuntimeConfig>("/settings/runtime-config"),
  patchRuntimeConfig: (body: RuntimeConfigPatch) => patchJson<RuntimeConfig>("/settings/runtime-config", body),
  testRuntimeConfig: (body: RuntimeConfigTestRequest) =>
    postJson<RuntimeConfigTestResponse>("/settings/runtime-config/test", body),
  databaseTarget: () => getJson<DatabaseTargetResponse>("/settings/database-target"),
  switchDatabaseTarget: (body: DatabaseTargetSwitchRequest) =>
    postJson<DatabaseTargetResponse>("/settings/database-target", body),
  restartRuntimeServices: () =>
    postJson<RuntimeServicesRestartResponse>("/settings/runtime-services/restart"),
  dataDiagnostics: () => getJson<DataDiagnostics>("/settings/data-diagnostics"),
  dataQualitySummary: () => getJson<Pick<DataDiagnostics, "decision_status" | "summary">>("/settings/data-quality-summary"),
  pushoverDeliveryLog: () => getJson<PushoverDeliveryLog>("/insights/notifications"),
  rearmStopNotification: (ticker: string) => postJson<{ ok: boolean; ticker: string; count: number }>(`/insights/notifications/stops/${encodeURIComponent(ticker)}/rearm`),
  rearmAtrNotification: (ticker: string) => postJson<{ ok: boolean; ticker: string; count: number }>(`/insights/notifications/atr/${encodeURIComponent(ticker)}/rearm`),
  patchSettings: (body: Partial<AppSettings>) => patchJson<AppSettings>("/settings", body),
  workspace: () => getJson<WorkspaceState>("/workspace"),
  patchWorkspace: (body: WorkspacePatch) => patchJson<WorkspaceState>("/workspace", body),
  addWorkspaceTicker: (ticker: string) => postJson<WorkspaceState>("/workspace/watchlist", { ticker }),
  removeWorkspaceTicker: (ticker: string) => deleteJson<WorkspaceState>(`/workspace/watchlist/${encodeURIComponent(ticker)}`),
  addRecentTicker: (ticker: string) => postJson<WorkspaceState>("/workspace/recent-tickers", { ticker }),
  tradeJournalEntries: (filters: TradeJournalFilters | string = {}) => {
    const params = new URLSearchParams();
    const resolved = typeof filters === "string" ? { query: filters } : filters;
    Object.entries(resolved).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
    });
    const query = params.size ? `?${params.toString()}` : "";
    return getJson<TradeJournalEntriesResponse>(`/trade-journal${query}`);
  },
  tradeJournalTrades: (filters: Pick<TradeJournalFilters, "query" | "date_from" | "date_to"> = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, String(value)); });
    return getJson<TradeJournalTradesResponse>(`/trade-journal/trades${params.size ? `?${params}` : ""}`);
  },
  tradeJournalAnalytics: (filters: Pick<TradeJournalFilters, "query" | "date_from" | "date_to"> & { group_by?: string; context?: string } = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, String(value)); });
    return getJson<TradeJournalAnalytics>(`/trade-journal/analytics${params.size ? `?${params}` : ""}`);
  },
  tradeJournalDefaults: (ticker: string, entryType: TradeJournalEntryType) =>
    getJson<TradeJournalDefaults>(
      `/trade-journal/defaults?ticker=${encodeURIComponent(ticker)}&entry_type=${entryType}`
    ),
  tradeJournalEntry: (entryId: string) =>
    getJson<TradeJournalEntryResponse>(`/trade-journal/${encodeURIComponent(entryId)}`),
  createTradeJournalEntry: (body: TradeJournalEntryRequest) =>
    postJson<TradeJournalEntryResponse>("/trade-journal", body),
  updateTradeJournalEntry: (entryId: string, body: TradeJournalEntryRequest) =>
    patchJson<TradeJournalEntryResponse>(`/trade-journal/${encodeURIComponent(entryId)}`, body),
  updateTradeJournalNotes: (entryId: string, body: TradeJournalNoteRequest) =>
    patchJson<TradeJournalEntryResponse>(`/trade-journal/${encodeURIComponent(entryId)}/notes`, body),
  closeTradeJournalEntry: (entryId: string) =>
    postJson<TradeJournalEntryResponse>(`/trade-journal/${encodeURIComponent(entryId)}/close`)
};
