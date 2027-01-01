"use client";
import { GlossaryText, GlossaryLabel } from "@/components/ui/explanation";


import { useMember } from "@/components/member";
import { useBetaMode } from "@/components/beta-mode-provider";

import { Building2, Loader2, RefreshCw, TrendingDown, TrendingUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatusChip } from "@/components/ui/status-chip";
import { api } from "@/lib/api/client";
import type { Institutional13FTrendItem, Job, Tone } from "@/lib/types/api";

export function Institutional13FPanel({ ticker }: { ticker: string }) {
  const member = useMember();
  const beta = useBetaMode() || !!member;
  const clean = ticker.toUpperCase();
  const queryClient = useQueryClient();
  const [refreshJobId, setRefreshJobId] = useState<string | null>(null);
  const handledRefreshJobId = useRef<string | null>(null);
  const query = useQuery({
    queryKey: ["institutional-13f", clean],
    queryFn: () => api.stockInstitutional13F(clean),
    staleTime: 60_000,
    refetchInterval: 60_000
  });
  const refreshJobQuery = useQuery({
    queryKey: ["job", refreshJobId],
    queryFn: () => api.job(refreshJobId ?? ""),
    enabled: !beta && Boolean(refreshJobId),
    refetchInterval: (pollQuery) => {
      const job = pollQuery.state.data as Job | undefined;
      return job && isTerminalJob(job) ? false : 1500;
    }
  });
  const refreshMutation = useMutation({
    mutationFn: () =>
      (beta ? Promise.reject(new Error("In der Beta nicht verfügbar")) : api.startJob({
        type: "refresh_sec13f",
        payload: {
          mode: "stock_detail",
          source: "stock_detail",
          tickers: [clean],
          limit_universe: 1,
          dataset_count: 2
        }
      })),
    onSuccess: (job) => {
      setRefreshJobId(job.job_id);
      handledRefreshJobId.current = null;
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    }
  });
  const item = query.data?.item;
  const preliminary = query.data?.preliminary;
  const comparison = preliminary?.matched_comparison;
  const sourceStatus = query.data?.source_status;
  const refreshJob = refreshJobQuery.data;
  const refreshRunning = Boolean(refreshJob && !isTerminalJob(refreshJob));

  useEffect(() => {
    if (!refreshJob || !isTerminalJob(refreshJob) || handledRefreshJobId.current === refreshJob.job_id) return;
    handledRefreshJobId.current = refreshJob.job_id;
    void queryClient.invalidateQueries({ queryKey: ["institutional-13f", clean] });
    void queryClient.invalidateQueries({ queryKey: ["stock-assessment", clean] });
    void queryClient.invalidateQueries({ queryKey: ["stock-assessment-ranking"] });
    void queryClient.invalidateQueries({ queryKey: ["jobs"] });
  }, [clean, queryClient, refreshJob]);

  return (
    <section className="rounded border border-[var(--border)] bg-[var(--panel)] p-5">
      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <Building2 className="size-5 text-[#8ea4c8]" />
            <h2 className="text-lg font-semibold">Institutionelle 13F-Trends</h2>
          </div>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {item ? `${item.previous_period ?? "-"} bis ${item.report_period}` : "Noch keine gespeicherten 13F-Trends."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip tone={item ? toneForTrend(item.trend) : "warning"}>{item ? trendLabel(item.trend) : "Keine Daten"}</StatusChip>
          {!beta && (<button
            className="inline-flex h-9 items-center justify-center gap-2 rounded border border-sky-300/30 bg-[var(--blue-soft)] px-3 text-sm font-medium text-[var(--blue)] transition hover:bg-sky-400/15 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={refreshMutation.isPending || refreshRunning}
            type="button"
            onClick={() => refreshMutation.mutate()}
          >
            {refreshMutation.isPending || refreshRunning ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />}
            {refreshRunning ? "13F läuft" : "13F für Aktie laden"}
          </button>)}
        </div>
      </div>

      {query.isLoading && <div className="text-sm text-[var(--muted)]">Lädt...</div>}
      {query.isError && <div className="text-sm text-[var(--red)]">13F-Trend konnte nicht geladen werden.</div>}
      {refreshMutation.isError && (
        <div className="mb-4 rounded border border-rose-300/25 bg-rose-950/20 p-3 text-sm text-[var(--red)]">
          13F-Refresh konnte nicht gestartet werden. Prüfe, ob bereits ein Worker-Job läuft.
        </div>
      )}
      {refreshJob?.status === "failed" && (
        <div className="mb-4 rounded border border-rose-300/25 bg-rose-950/20 p-3 text-sm text-[var(--red)]">
          {refreshJob.error_message || "13F-Refresh ist fehlgeschlagen."}
        </div>
      )}
      {refreshJob && refreshJob.status !== "failed" ? (
        <div className="mb-4 rounded border border-emerald-300/20 bg-emerald-950/20 p-3 text-sm text-[var(--green)]">
          {refreshRunning
            ? `${refreshJob.current_step || "13F-Refresh läuft"} · ${refreshJob.progress}%`
            : "13F-Refresh wurde abgeschlossen. Die Detaildaten wurden neu geladen."}
        </div>
      ) : null}
      {!query.isLoading && !query.isError && !item && (
        <div className="rounded border border-dashed border-[var(--border)] bg-[var(--panel)] p-5 text-sm text-[var(--muted)]">
          Lade 13F direkt für {clean}<GlossaryText text={". Der Worker nutzt die offiziellen SEC-Datensätze und speichert danach aggregierte Ticker-Trends, sofern der Ticker im aktuellen 13F-Universum gefunden wird. 13F-Trends brauchen ein passendes SEC-CUSIP-Mapping und mindestens zwei vergleichbare Berichtsperioden. "} /></div>
      )}
      {item && (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <Metric label="Große Institutionen" value={number(item.large_holder_count)} detail={delta(item.large_holder_delta)} trend={item.large_holder_delta} />
          <Metric label="Alle 13F-Halter" value={number(item.holder_count)} detail={delta(item.holder_count_delta)} trend={item.holder_count_delta} />
          <Metric label="Marktwert" value={usd(item.total_value_usd)} detail={pct(item.total_value_delta_pct)} trend={item.total_value_delta_pct} />
          <Metric label="Aktien" value={compact(item.total_shares)} detail={pct(item.total_shares_delta_pct)} trend={item.total_shares_delta_pct} />
        </div>
      )}
      {preliminary && (
        <div className="mt-4 rounded border border-sky-300/25 bg-[var(--blue-soft)] p-4 text-sm">
          <div className="font-semibold">Neue Meldungen zum {preliminary.report_period} · vorläufig</div>
          <p className="mt-1 text-[var(--muted)]">
            Bisher melden {number(preliminary.holder_count)} Institutionen Bestände in {clean}:
            {" "}{compact(preliminary.total_shares)} Aktien im Wert von {usd(preliminary.total_value_usd)}.
            Das Quartal ist noch unvollständig. Diese Teilmenge wird deshalb nicht mit den gesamten
            Halterzahlen des Vorquartals verglichen und fließt nicht in den Trend-Score ein.
          </p>
          {comparison ? (
            <div className="mt-4 border-t border-sky-300/20 pt-4">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-semibold">Vergleich gleicher Melder · vorläufig</h3>
                <StatusChip tone={toneForTrend(comparison.trend)}>{trendLabel(comparison.trend)}</StatusChip>
              </div>
              <p className="mt-2 text-[var(--muted)]">
                {number(comparison.matched_holders_count)} Institutionen mit Beständen in {clean} in mindestens
                einem der beiden Quartale haben für beide Stichtage gemeldet.
                Ihr Aktienbestand: {compact(comparison.previous_shares)} zum {comparison.previous_period}
                {" → "}{compact(comparison.current_shares)} zum {preliminary.report_period}
                {comparison.shares_delta_pct != null ? ` (${pct(comparison.shares_delta_pct)}).` : "."}
              </p>
              <p className="mt-2">
                Bestand erhöht: {number(comparison.increased_count)} · verringert: {number(comparison.decreased_count)}.
                {" "}Darin neue Positionen: {number(comparison.new_positions_count)} · vollständig aufgelöst: {number(comparison.exited_positions_count)}.
              </p>
              <p className="mt-2 text-xs text-[var(--muted)]">
                Nur Institutionen mit vollständigen Meldungen für beide Quartale werden verglichen.
                Fehlende Meldungen zählen nicht als Verkäufe. Aktienbestände sind nicht splitbereinigt;
                Kapitalmaßnahmen können Veränderungen verursachen. Der Vergleich fließt nicht in den Trend-Score ein.
              </p>
            </div>
          ) : (
            <p className="mt-3 text-[var(--muted)]">Noch kein Vergleich gleicher Melder verfügbar.</p>
          )}
        </div>
      )}
      {(sourceStatus?.refresh_status === "error" || sourceStatus?.refresh_overdue) && (
        <p className="mt-4 text-sm text-[var(--yellow)]" role="status">
          {sourceStatus.refresh_overdue
            ? "Seit mindestens einem Geschäftstag ohne erfolgreichen EDGAR-Abruf."
            : "Der letzte EDGAR-Abruf ist fehlgeschlagen."}
          {sourceStatus.last_attempt_at
            ? ` Letzter Versuch: ${new Date(sourceStatus.last_attempt_at).toLocaleString("de-DE")}.`
            : ""}
          {" "}Gespeicherte Meldungen werden weiter angezeigt.
        </p>
      )}
      {sourceStatus?.checked_at && (
        <p className="mt-4 text-xs text-[var(--muted)]">
          Letzter erfolgreicher EDGAR-Abruf: {new Date(sourceStatus.checked_at).toLocaleString("de-DE")}.
          {sourceStatus.latest_filing_date ? ` Neueste geladene Einreichung: ${sourceStatus.latest_filing_date}.` : ""}
          {sourceStatus.refresh_interval_hours ? ` Automatische Prüfung: ${sourceStatus.refresh_interval_hours === 1 ? "stündlich" : `alle ${sourceStatus.refresh_interval_hours} Stunden`}.` : ""}
          {sourceStatus.next_check_at ? ` Nächste Prüfung vorgesehen: ${new Date(sourceStatus.next_check_at).toLocaleString("de-DE")}.` : ""}
          {sourceStatus.daily_index_checked
            ? ` Tagesindex abgeglichen: ${sourceStatus.daily_index_checked}.`
            : ""}
          {sourceStatus.daily_index_error ? " Der Abgleich mit dem Tagesindex war vorübergehend nicht verfügbar." : ""}
        </p>
      )}
      {Boolean(sourceStatus?.excluded_filings_count) && (
        <p className="mt-2 text-xs text-[var(--yellow)]" role="status">
          {sourceStatus?.excluded_filings_count} SEC-Meldung(en) enthalten widersprüchliche Quelldaten und
          wurden separat archiviert. Sie ersetzen keine geprüften Bestände.
        </p>
      )}
    </section>
  );
}

function Metric({
  label,
  value,
  detail,
  trend
}: {
  label: string;
  value: string;
  detail: string;
  trend?: number | null;
}) {
  const positive = typeof trend === "number" && trend > 0;
  const negative = typeof trend === "number" && trend < 0;
  return (
    <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-4">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="text-xs uppercase text-[var(--muted)]"><GlossaryLabel text={label} /></div>
        {positive ? <TrendingUp className="size-4 text-[var(--green)]" /> : negative ? <TrendingDown className="size-4 text-[var(--red)]" /> : null}
      </div>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
      <div className={negative ? "mt-1 text-xs text-[var(--red)]" : positive ? "mt-1 text-xs text-[var(--green)]" : "mt-1 text-xs text-[var(--muted)]"}>
        {detail}
      </div>
    </div>
  );
}

function toneForTrend(trend: Institutional13FTrendItem["trend"]): Tone {
  if (trend === "positive" || trend === "new") return "good";
  if (trend === "negative") return "bad";
  if (trend === "neutral") return "neutral";
  return "warning";
}

function trendLabel(trend: Institutional13FTrendItem["trend"]) {
  return ({ positive: "Positiv", negative: "Negativ", neutral: "Neutral", new: "Neu", missing: "Keine Daten" } as Record<string, string>)[trend] ?? "Keine Daten";
}

function isTerminalJob(job: Job) {
  return ["done", "failed", "skipped", "cancelled"].includes(job.status);
}

function number(value?: number | null) {
  if (typeof value !== "number") return "-";
  return value.toLocaleString("de-DE");
}

function delta(value?: number | null) {
  if (typeof value !== "number") return "-";
  return `${value >= 0 ? "+" : ""}${value.toLocaleString("de-DE")} vs. Vorquartal`;
}

function pct(value?: number | null) {
  if (typeof value !== "number") return "-";
  return `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function usd(value?: number | null) {
  if (typeof value !== "number") return "-";
  if (value >= 1_000_000_000) return `$${(value / 1_000_000_000).toFixed(1)} Mrd.`;
  if (value >= 1_000_000) return `$${(value / 1_000_000).toFixed(1)} Mio.`;
  return `$${value.toLocaleString("de-DE", { maximumFractionDigits: 0 })}`;
}

function compact(value?: number | null) {
  if (typeof value !== "number") return "-";
  if (value >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(1)} Mrd.`;
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)} Mio.`;
  return value.toLocaleString("de-DE", { maximumFractionDigits: 0 });
}
