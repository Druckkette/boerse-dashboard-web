"use client";
import { GlossaryLabel } from "@/components/ui/explanation";


import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, RotateCw } from "lucide-react";
import { useState } from "react";
import { StatusChip } from "@/components/ui/status-chip";
import journal from "@/components/ui/journal-shell.module.css";
import { api } from "@/lib/api/client";
import type { SectorRankingPoint, SectorRankingRow } from "@/lib/types/api";
import { labelForStatus, toneForStatus } from "./data-status";

type Mode = "daily" | "weekly";
type PerformanceView = "return" | "rank";

export function SectorRankingPanel() {
  const [mode, setMode] = useState<Mode>("daily");
  const [performanceView, setPerformanceView] = useState<PerformanceView>("return");
  const query = useQuery({
    queryKey: ["market-sectors", mode],
    queryFn: () => api.marketSectors(mode, 15),
    staleTime: 60_000
  });
  const data = query.data;

  return (
    <div className="space-y-4">
      <section className="rounded-[14px] border border-[#e3e8ef] bg-white px-4 py-3 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <StatusChip tone={data ? toneForStatus(data.data_status) : "neutral"}>
            {data ? labelForStatus(data.data_status) : "lädt"}
          </StatusChip>
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex flex-col gap-1">
              <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#687386]">Zeitraum</span>
              <div className="inline-flex rounded border border-[var(--border)] bg-[var(--panel)] p-1">
                {(["daily", "weekly"] as const).map((item) => (
                  <button
                    key={item}
                    className={[
                      "rounded-[8px] px-3 py-1.5 text-xs font-semibold transition",
                      mode === item ? "bg-[var(--green-soft)] text-[var(--green)]" : "text-[var(--muted)] hover:text-[var(--text)]"
                    ].join(" ")}
                    type="button"
                    aria-pressed={mode === item}
                    onClick={() => setMode(item)}
                  >
                    {item === "daily" ? "Tagesansicht" : "Wochenansicht"}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex flex-col gap-1">
              <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#687386]">Anzeige</span>
              <div className="inline-flex rounded border border-[var(--border)] bg-[var(--panel)] p-1">
                {(["return", "rank"] as const).map((item) => (
                  <button
                    key={item}
                    className={[
                      "rounded-[8px] px-3 py-1.5 text-xs font-semibold transition",
                      performanceView === item ? "bg-[var(--green-soft)] text-[var(--green)]" : "text-[var(--muted)] hover:text-[var(--text)]"
                    ].join(" ")}
                    type="button"
                    aria-pressed={performanceView === item}
                    onClick={() => setPerformanceView(item)}
                  >
                    {item === "return" ? "% Gewinn" : "Platz Ranking"}
                  </button>
                ))}
              </div>
            </div>
            <button
              className="inline-flex h-8 items-center gap-2 rounded-[8px] border border-[#d8e1ea] bg-white px-3 text-xs font-semibold text-[#172033] transition hover:border-[#0f766e]"
              type="button"
              onClick={() => query.refetch()}
            >
              <RotateCw size={15} className={query.isFetching ? "animate-spin text-[var(--green)]" : "text-[var(--muted)]"} />
              Aktualisieren
            </button>
          </div>
        </div>
      </section>

      {query.isLoading && (
        <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-5 text-sm text-[var(--muted)]">
          Sektordaten werden geladen...
        </div>
      )}
      {query.error && (
        <div className="rounded border border-rose-400/40 bg-[var(--red-soft)] p-5 text-sm text-[var(--red)]">
          Sektor-API nicht erreichbar.
        </div>
      )}
      {!query.isLoading && !query.error && data && data.rows.length === 0 && (
        <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-5 text-sm text-[var(--muted)]">
          Keine Sektorpreise im Cache. Starte auf der Jobs-Seite den Price-Refresh mit Preset `sector` oder `all`.
        </div>
      )}
      {data && data.rows.length > 0 && (
        <>
          <div className="grid gap-3 xl:grid-cols-2">
            <SectorSummary title="Top 3 Sektoren" rows={data.top} direction="up" />
            <SectorSummary title="Flop 3 Sektoren" rows={data.bottom} direction="down" />
          </div>
          <section className="rounded-[14px] border border-[#e3e8ef] bg-white p-4 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
            <div className="mb-3 flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h2 className="text-base font-semibold">Performance-Tabelle</h2>
                <p className="text-sm text-[var(--muted)]">Stand {data.as_of}</p>
              </div>
              <StatusChip tone="neutral">{performanceView === "return" ? "% Gewinn" : "Platz Ranking"}</StatusChip>
            </div>
            <SectorPerformanceTable points={data.history} view={performanceView} />
          </section>
        </>
      )}
    </div>
  );
}

function SectorSummary({
  direction,
  rows,
  title
}: {
  direction: "up" | "down";
  rows: SectorRankingRow[];
  title: string;
}) {
  const Icon = direction === "up" ? ArrowUpRight : ArrowDownRight;
  const tone = direction === "up" ? "text-[var(--green)]" : "text-[var(--red)]";
  return (
    <section className="rounded-[14px] border border-[#e3e8ef] bg-white p-4 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold"><GlossaryLabel text={title} /></h2>
        <Icon className={tone} size={19} />
      </div>
      <div className="space-y-2">
        {rows.map((row) => (
          <div key={row.ticker} className="flex items-center justify-between gap-3 border-b border-[#eef2f6] pb-2 last:border-0 last:pb-0">
            <div>
              <div className="font-medium">{row.name}</div>
              <div className="text-xs text-[var(--muted)]">{row.ticker} · Rang {row.rank}</div>
            </div>
            <div className={["text-right text-lg font-semibold tabular-nums", row.return_pct >= 0 ? "text-[var(--green)]" : "text-[var(--red)]"].join(" ")}>
              {formatPct(row.return_pct)}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function SectorPerformanceTable({ points, view }: { points: SectorRankingPoint[]; view: PerformanceView }) {
  const dates = Array.from(new Set(points.map((point) => point.date)))
    .sort((left, right) => right.localeCompare(left))
    .slice(0, 15);
  const lookup = new Map(points.map((point) => [`${point.date}:${point.ticker}`, point]));
  const latestDate = dates[0];
  const sectors = Array.from(new Set(points.map((point) => point.ticker))).sort((left, right) => {
    const leftLatest = lookup.get(`${latestDate}:${left}`);
    const rightLatest = lookup.get(`${latestDate}:${right}`);
    if (view === "rank") {
      return (leftLatest?.rank ?? Number.MAX_SAFE_INTEGER) - (rightLatest?.rank ?? Number.MAX_SAFE_INTEGER);
    }
    return (rightLatest?.return_pct ?? Number.NEGATIVE_INFINITY) - (leftLatest?.return_pct ?? Number.NEGATIVE_INFINITY);
  });

  return (
    <div className={journal.tableScroll} role="region" aria-label="Sektorentwicklung nach Handelstag" tabIndex={0}>
      <table className="w-full min-w-[900px] border-collapse text-xs">
        <thead>
          <tr className="border-b border-[var(--border)] text-left uppercase text-[var(--muted)]">
            <th scope="col" data-journal-column className="py-3 pr-3">Sektor</th>
            {dates.map((date) => (
              <th key={date} className="px-2 py-3 text-center tabular-nums">
                {date.slice(5)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sectors.map((ticker) => {
            const first = points.find((point) => point.ticker === ticker);
            return (
              <tr key={ticker} className="border-b border-[var(--border)] last:border-0">
                <th scope="row" data-journal-column className="py-3 pr-3 text-left font-normal">
                  <div className="font-medium text-[var(--text)]">{ticker}</div>
                  <div className="text-[var(--muted)]">{first?.name ?? ticker}</div>
                </th>
                {dates.map((date) => {
                  const item = lookup.get(`${date}:${ticker}`);
                  return (
                    <td key={date} className="px-2 py-3 text-center">
                      {view === "rank" ? (
                        <span className={rankClass(item?.rank)}>{item ? `#${item.rank}` : "-"}</span>
                      ) : (
                        <span className={pctClass(item?.return_pct)}>{item ? formatPct(item.return_pct) : "-"}</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function pctClass(value?: number | null) {
  if (value === null || value === undefined) return "text-[var(--muted)]";
  return value >= 0 ? "text-[var(--green)]" : "text-[var(--red)]";
}

function rankClass(rank?: number) {
  if (!rank) return "text-[var(--muted)]";
  if (rank <= 3) return "rounded bg-[var(--green-soft)] px-2 py-1 text-[var(--green)]";
  if (rank >= 9) return "rounded bg-[var(--red-soft)] px-2 py-1 text-[var(--red)]";
  return "rounded bg-[var(--teal-soft)] px-2 py-1 text-[var(--text)]";
}

function formatPct(value: number) {
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}
