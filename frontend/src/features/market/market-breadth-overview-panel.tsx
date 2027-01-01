"use client";
import { GlossaryLabel } from "@/components/ui/explanation";


import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMember } from "@/components/member";
import { useBetaMode } from "@/components/beta-mode-provider";
import { ChevronDown, RotateCw } from "lucide-react";
import { api } from "@/lib/api/client";
import { formatPercent } from "@/lib/format";
import type { Job, MarketBreadthSignal, Tone } from "@/lib/types/api";
import { labelForStatus } from "./data-status";
import { marketDate } from "./market-journal-presentation";
import styles from "./market-journal.module.css";
import { useMarketRefetchInterval } from "./query-timing";

function jobIsRunning(job?: Job) {
  return job?.status === "queued" || job?.status === "running";
}

export function MarketBreadthOverviewPanel({ ticker = "^GSPC" }: { ticker?: string }) {
  const member = useMember();
  const beta = useBetaMode() || !!member;
  const queryClient = useQueryClient();
  const refetchInterval = useMarketRefetchInterval();
  const query = useQuery({
    queryKey: ["market-breadth-overview", ticker],
    queryFn: () => api.marketBreadthOverview(260, ticker),
    staleTime: 60_000,
    refetchInterval: refetchInterval
  });
  const refresh = useMutation({
    mutationFn: () => api.startJob({ type: "smart_refresh_market_data", payload: { scope: "market_breadth", source: "market_breadth" } })
  });
  const jobId = refresh.data?.job_id;
  const progress = useQuery({
    queryKey: ["market-breadth-job", jobId],
    queryFn: () => api.jobProgress(jobId!),
    initialData: refresh.data,
    enabled: Boolean(jobId),
    refetchInterval: query => jobIsRunning(query.state.data) ? 1800 : false,
  });
  const job = progress.data;
  const running = jobIsRunning(job);
  const published = job?.result.breadth_snapshot_date;
  const waitReason = job?.result.breadth_wait_reason;
  useEffect(() => {
    if (jobId && job?.status === "done") {
      void queryClient.invalidateQueries({ queryKey: ["market-breadth-overview"] });
    }
  }, [jobId, job?.status, queryClient]);

  if (!query.data) return <p className={styles.signalEmpty} role="status">
    {query.isLoading ? "Marktbreite lädt …" : "Marktbreite ist aktuell nicht erreichbar."}
  </p>;
  const data = query.data;
  const covered = data.covered_universe ?? (data.requested_universe == null ? null : Math.round(data.coverage_ratio * data.requested_universe));
  const observedTime = data.observed_at ? new Date(data.observed_at).toLocaleTimeString("de-DE", {
    hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin",
  }) : null;
  return <>
    <div className={styles.categoryMeta}>
      <div>
        <p className={styles.eyebrow}>Datenabdeckung</p>
        <p className={styles.categoryValue}>{data.source === "missing" ? "—" : `${(data.coverage_ratio * 100).toLocaleString("de-DE", { maximumFractionDigits: 2 })} %`}</p>
        <p className={styles.muted}>{covered != null && data.requested_universe != null && `${covered.toLocaleString("de-DE")} von ${data.requested_universe.toLocaleString("de-DE")} Titeln · `}{data.as_of && `Stand ${marketDate(data.as_of)} · `}{data.intraday && `Vorläufig${observedTime ? ` bis ${observedTime} Uhr` : ""} · `}{labelForStatus(data.data_status)}</p>
        {data.coverage_target_ratio != null && data.coverage_ratio < data.coverage_target_ratio &&
          <p className={styles.muted}>Abdeckungsziel von {data.coverage_target_ratio * 100} % noch offen</p>}
      </div>
      <button className={styles.signalRefresh} type="button"
        disabled={beta ? query.isFetching : refresh.isPending || running}
        onClick={() => beta ? void query.refetch() : refresh.mutate()}>
        <RotateCw size={14} aria-hidden="true" className={refresh.isPending || running || query.isFetching ? "animate-spin" : undefined} />
        {beta ? "Datenstand neu laden" : running ? "Marktbreite wird aktualisiert …" : "Marktbreite aktualisieren"}
      </button>
    </div>
    {!beta && (job || refresh.isPending || refresh.isError) && <div className={styles.breadthProgress} role="status">
      {refresh.isPending ? <strong>Aktualisierung wird angefordert …</strong>
        : refresh.isError ? <strong>{refresh.error.message}</strong>
        : job && <>
          <strong>{job.status === "queued" ? "Aktualisierung wartet in der Warteschlange"
            : running ? job.current_step || "Aktualisierung läuft"
            : job.status === "done" && typeof published === "string" ? `Marktbreite für ${marketDate(published)} veröffentlicht`
            : job.status === "done" ? "Kein neuer Marktbreitenstand veröffentlicht"
            : job.status === "cancelled" ? "Aktualisierung abgebrochen" : "Aktualisierung fehlgeschlagen"}</strong>
          <p>{job.error_message || (typeof waitReason === "string" ? waitReason : job.message)}</p>
          {running && <progress aria-label="Fortschritt der Marktbreite-Aktualisierung" value={job.progress} max={100} />}
          {progress.isError && running && <p>Der Jobstatus konnte gerade nicht abgerufen werden.</p>}
        </>}
    </div>}
    {data.data_status === "stale" && <p className={styles.signalEmpty} role="status">
      {data.intraday ? "Angezeigt wird der letzte vorläufige Stand." : "Für den aktuellen Handelstag wurde noch keine Marktbreite veröffentlicht."} Die Berechnung läuft automatisch nach dem Kursabruf, sobald genügend Kursdaten vorliegen.
    </p>}
    {query.isError && <p className={styles.signalEmpty} role="status">Aktualisierung fehlgeschlagen. Angezeigt wird der zuletzt geladene Stand.</p>}
    {data.signals.length ? <div className={styles.categoryRows}>{data.signals.map(signal => <BreadthSignalRow key={signal.key} signal={signal} />)}</div>
      : <p className={styles.signalEmpty}>{data.message || "Keine Marktbreite-Signale verfügbar."}</p>}
  </>;
}

function BreadthSignalRow({ signal }: { signal: MarketBreadthSignal }) {
  const hasDetails = signal.key === "equal_weight_etfs" || signal.key === "russell_vs_sp500";
  const content = <>
    <span className={styles.categoryCopy}><strong><GlossaryLabel text={signal.title} /></strong><small>{signal.detail}</small>{signal.comment && <small>{signal.comment}</small>}</span>
    <span className={styles.categoryReading} data-tone={signal.tone}>
      <strong className={styles.mono}>{signal.value}</strong><small>{toneLabel(signal.tone)}</small>
    </span>
    {hasDetails && <ChevronDown size={15} aria-hidden="true" />}
  </>;
  if (!hasDetails) return <div className={styles.categoryRow}>{content}</div>;
  return <details className={styles.categoryDetails}>
    <summary className={styles.categoryRow}>{content}</summary>
    {signal.key === "equal_weight_etfs" ? <EqualWeightDetails signal={signal} /> : <RussellDetails signal={signal} />}
  </details>;
}

function EqualWeightDetails({ signal }: { signal: MarketBreadthSignal }) {
  const tickers = readRecord(signal.metrics.tickers);
  return <div className={styles.signalMetrics}><EtfMetric label="RSP" values={readRecord(tickers.RSP)} /><EtfMetric label="QQEW" values={readRecord(tickers.QQEW)} /></div>;
}

function EtfMetric({ label, values }: { label: string; values: Record<string, unknown> }) {
  const drawdown = readNumber(values.drawdown_from_high_pct);
  const day = readNumber(values.day_pct);
  return <div className={styles.categoryMetric}><strong><GlossaryLabel text={label} /></strong>
    <small>Tag <span className={styles.signedPercent} data-tone={day == null || day === 0 ? "neutral" : day > 0 ? "good" : "bad"}>{formatPercent(day)}</span> · 52W {drawdown === undefined ? "–" : `-${drawdown.toFixed(1)}%`}</small>
  </div>;
}

function RussellDetails({ signal }: { signal: MarketBreadthSignal }) {
  return <div className={styles.signalMetrics}><Mini label="Russell 20T" value={formatPercent(readNumber(signal.metrics.russell_return_20d_pct))} /><Mini label="S&P 20T" value={formatPercent(readNumber(signal.metrics.sp500_return_20d_pct))} /><Mini label="Relativ" value={formatPercent(readNumber(signal.metrics.relative_return_20d_pct))} /></div>;
}

function Mini({ label, value }: { label: string; value: string }) {
  return <div className={styles.categoryMetric}><small><GlossaryLabel text={label} /></small><strong className={styles.mono}>{value}</strong></div>;
}

function readRecord(value: unknown): Record<string, unknown> { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {}; }
function readNumber(value: unknown) { return typeof value === "number" && Number.isFinite(value) ? value : undefined; }
function toneLabel(tone: Tone) { return tone === "good" ? "Bestanden" : tone === "bad" ? "Warnung" : tone === "warning" ? "Wachsam" : "Neutral"; }
