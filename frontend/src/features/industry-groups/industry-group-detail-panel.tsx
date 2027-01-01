"use client";
import { GlossaryLabel } from "@/components/ui/explanation";


import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { LineChartCard } from "@/components/ui/line-chart-card";
import journal from "@/components/ui/journal-shell.module.css";
import { api } from "@/lib/api/client";
import type { IndustryGroupStockRow } from "@/lib/types/api";

type MemberSort =
  | "group_rank"
  | "overall_score"
  | "stock_rs"
  | "fundamental_score"
  | "chart_behavior_score"
  | "moving_average_score"
  | "return_1d"
  | "return_1w"
  | "return_1m"
  | "return_3m"
  | "return_6m"
  | "return_12m";
type ChartRange = "1m" | "3m" | "6m" | "ytd" | "1y";

export function IndustryGroupDetailPanel({ groupCode }: { groupCode: string }) {
  const [sort, setSort] = useState<MemberSort>("group_rank");
  const [chartRange, setChartRange] = useState<ChartRange>("1y");
  const query = useQuery({
    queryKey: ["industry-group-detail", groupCode],
    queryFn: () => api.industryGroupDetail(groupCode),
    staleTime: 60_000
  });
  const data = query.data;
  const chartPoints = useMemo(
    () => performanceRange(data?.performance_series ?? [], chartRange),
    [chartRange, data?.performance_series]
  );
  const members = useMemo(() => {
    const rows = [...(data?.members ?? [])];
    rows.sort((left, right) => compareMembers(left, right, sort));
    return rows;
  }, [data?.members, sort]);

  if (query.isLoading) return <div className="rounded-[14px] border border-[#e3e8ef] bg-white p-4 text-sm text-[#687386]">Industry Group wird geladen…</div>;
  if (query.isError || !data) return <div className="rounded-[14px] border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">Industry Group konnte nicht geladen werden.</div>;

  const group = data.group;
  return (
    <div className="space-y-4">
      <section className="rounded-[14px] border border-[#e3e8ef] bg-white p-4 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#687386]">{group.code}</div>
            <h1 className="mt-1 text-2xl font-semibold text-[#172033]">{group.name}</h1>
            <p className="mt-1 text-sm text-[#687386]">{group.sector} → {group.industry_family} · {group.member_count} Aktien</p>
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Metric label="RS" value={group.rs_score != null ? Math.round(group.rs_score).toString() : "–"} />
            <Metric label="Rank" value={rankLabel(group)} />
            <Metric label="Δ 5D" value={momentum(group.rank_change_5d)} />
            <Metric label="Δ 20D" value={momentum(group.rank_change_20d)} />
          </div>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <ReturnTile label="1M" value={group.return_1m} excess={group.excess_return_1m} />
          <ReturnTile label="3M" value={group.return_3m} excess={group.excess_return_3m} />
          <ReturnTile label="6M" value={group.return_6m} excess={group.excess_return_6m} />
          <ReturnTile label="12M" value={group.return_12m} excess={group.excess_return_12m} />
        </div>
      </section>

      <section className="rounded-[14px] border border-[#e3e8ef] bg-white p-4 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-[#172033]">Performance vs. {group.benchmark_ticker}</h2>
            <p className="text-xs text-[#687386]">Gleichgewichteter Gruppenindex, je Zeitraum auf 100 normiert.</p>
          </div>
          <div className="flex flex-wrap gap-1">
            {(["1m", "3m", "6m", "ytd", "1y"] as ChartRange[]).map((range) => (
              <button
                key={range}
                type="button"
                onClick={() => setChartRange(range)}
                className={`rounded-[8px] px-2.5 py-1.5 text-xs font-semibold transition ${
                  chartRange === range ? "bg-[#0f766e] text-white" : "bg-[#f3f6f8] text-[#687386] hover:text-[#172033]"
                }`}
              >
                {range.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        <LineChartCard
          title="Industry Group Performance"
          caption={`Industry Group vs. ${group.benchmark_ticker}`}
          points={chartPoints}
          series={[
            { key: "group_index", label: "Industry Group", color: "var(--teal)", formatter: (value) => value.toFixed(1) },
            { key: "benchmark_index", label: group.benchmark_ticker, color: "var(--blue)", formatter: (value) => value.toFixed(1) }
          ]}
          hideTextHeader
        />
      </section>

      <section className="rounded-[14px] border border-[#e3e8ef] bg-white p-4 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
        <h2 className="font-semibold text-[#172033]">Top 3 Aktien der Gruppe</h2>
        <div className="mt-3 grid gap-3 lg:grid-cols-3">
          {data.top_stocks.map((item) => <TopStock key={item.ticker} item={item} />)}
        </div>
      </section>

      <section className="overflow-hidden rounded-[14px] border border-[#e3e8ef] bg-white shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
        <div className="flex flex-wrap items-end justify-between gap-3 p-4">
          <div>
            <h2 className="font-semibold text-[#172033]">Aktien der Gruppe</h2>
            <p className="text-xs text-[#687386]">Rangfolge verwendet das bestehende zentrale Aktienranking.</p>
          </div>
          <label className="grid gap-1 text-xs text-[#687386]">Sortierung
            <select className="h-10 rounded-[9px] border border-[#d8e1ea] bg-white px-3 text-sm text-[#172033]" value={sort} onChange={(event) => setSort(event.target.value as MemberSort)}>
              <option value="group_rank">Gruppenrang</option>
              <option value="overall_score">Gesamtscore</option>
              <option value="stock_rs">Stock RS</option>
              <option value="fundamental_score">Fundamental Score</option>
              <option value="chart_behavior_score">Chart Score</option>
              <option value="moving_average_score">MA Score</option>
              <option value="return_1d">1D</option>
              <option value="return_1w">1W</option>
              <option value="return_1m">1M</option>
              <option value="return_3m">3M</option>
              <option value="return_6m">6M</option>
              <option value="return_12m">12M</option>
            </select>
          </label>
        </div>
        <div className={journal.tableScroll} role="region" aria-label="Aktienranking der Branche" tabIndex={0}>
          <table className="w-full min-w-[1120px] text-left text-sm">
            <thead className="border-y border-[#e3e8ef] bg-[#f6f8fb] text-xs text-[#687386]"><tr>
              {["Rank", "Aktie", "Score", "Stock RS", "Fund.", "Chart", "MA", "1D", "1W", "1M", "3M", "6M", "12M", "Kurs", "Issuer"].map((label) => <th key={label} scope="col" data-journal-column={label === "Aktie" || undefined} className="px-3 py-3 font-medium"><GlossaryLabel text={label} /></th>)}
            </tr></thead>
            <tbody>
              {members.map((item) => <tr key={item.ticker} className="border-b border-[#eef2f6] last:border-0 hover:bg-[#f9fbfc]">
                <td className="px-3 py-3 font-semibold">#{item.group_rank}</td>
                <th scope="row" data-journal-column className="px-3 py-3 font-normal"><Link href={`/stocks/${encodeURIComponent(item.ticker)}`} className="font-semibold text-[#0f766e] hover:underline">{item.ticker}</Link><div className="max-w-56 truncate text-xs text-[#687386]">{item.name}</div></th>
                <td className="px-3 py-3">{item.overall_score ?? "–"}</td>
                <td className="px-3 py-3">{item.stock_rs ?? "–"}</td>
                <td className="px-3 py-3">{item.fundamental_score ?? "–"}</td>
                <td className="px-3 py-3">{item.chart_behavior_score ?? "–"}</td>
                <td className="px-3 py-3">{item.moving_average_score ?? "–"}</td>
                <td className={pctClass(item.return_1d)}>{pct(item.return_1d)}</td>
                <td className={pctClass(item.return_1w)}>{pct(item.return_1w)}</td>
                <td className={pctClass(item.return_1m)}>{pct(item.return_1m)}</td>
                <td className={pctClass(item.return_3m)}>{pct(item.return_3m)}</td>
                <td className={pctClass(item.return_6m)}>{pct(item.return_6m)}</td>
                <td className={pctClass(item.return_12m)}>{pct(item.return_12m)}</td>
                <td className="px-3 py-3 tabular-nums">{typeof item.latest_close === "number" ? item.latest_close.toFixed(2) : "–"}</td>
                <td className="px-3 py-3 text-xs text-[#687386]">{item.issuer_representative ? "RS-Repräsentant" : `über ${item.representative_ticker ?? "–"}`}</td>
              </tr>)}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="min-w-28 rounded-[10px] border border-[#e3e8ef] bg-[#f9fbfc] p-3"><div className="text-xs text-[#687386]"><GlossaryLabel text={label} /></div><div className="mt-1 font-semibold text-[#172033]">{value}</div></div>;
}

function rankLabel(group: {
  is_ranked: boolean;
  rank?: number | null;
  ranked_group_count: number;
  rank_status: "ranked" | "small_group" | "insufficient_history";
}) {
  if (group.is_ranked && group.rank) return `#${group.rank}/${group.ranked_group_count}`;
  if (group.rank_status === "small_group") return "Kleine Gruppe";
  return "Historie fehlt";
}

function ReturnTile({ label, value, excess }: { label: string; value?: number | null; excess?: number | null }) {
  return <div className="rounded-[10px] border border-[#e3e8ef] p-3"><div className="text-xs text-[#687386]"><GlossaryLabel text={label} /></div><div className={`mt-1 text-lg font-semibold ${typeof value === "number" && value >= 0 ? "text-emerald-700" : "text-rose-700"}`}>{pct(value)}</div><div className="mt-1 text-xs text-[#687386]">vs. Benchmark {pct(excess)}</div></div>;
}

function TopStock({ item }: { item: IndustryGroupStockRow }) {
  return <Link href={`/stocks/${encodeURIComponent(item.ticker)}`} className="rounded-[10px] border border-[#e3e8ef] bg-[#f9fbfc] p-3 transition hover:border-[#0f766e]"><div className="font-semibold text-[#172033]">#{item.group_rank} {item.ticker}</div><div className="mt-1 truncate text-xs text-[#687386]">{item.name}</div><div className="mt-2 text-xs text-[#475569]">Score {item.overall_score ?? "–"} · RS {item.stock_rs ?? "–"}</div></Link>;
}

function compareMembers(left: IndustryGroupStockRow, right: IndustryGroupStockRow, sort: MemberSort) {
  if (sort === "group_rank") return left.group_rank - right.group_rank;
  const a = left[sort] as number | null | undefined;
  const b = right[sort] as number | null | undefined;
  return (b ?? Number.NEGATIVE_INFINITY) - (a ?? Number.NEGATIVE_INFINITY);
}

function pct(value?: number | null) {
  if (typeof value !== "number") return "–";
  return `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function pctClass(value?: number | null) {
  return `px-3 py-3 tabular-nums ${typeof value === "number" ? (value >= 0 ? "text-emerald-700" : "text-rose-700") : "text-[#687386]"}`;
}

function momentum(value?: number | null) {
  if (typeof value !== "number") return "–";
  if (value > 0) return `↑ ${value}`;
  if (value < 0) return `↓ ${Math.abs(value)}`;
  return "→ 0";
}

function performanceRange(
  points: { date: string; group_index: number; benchmark_index: number }[],
  range: ChartRange
) {
  if (points.length < 2) return points;
  let selected = points;
  if (range === "ytd") {
    const year = points[points.length - 1].date.slice(0, 4);
    selected = points.filter((point) => point.date >= `${year}-01-01`);
  } else {
    const sessions = { "1m": 22, "3m": 64, "6m": 127, "1y": 253 }[range];
    selected = points.slice(-sessions);
  }
  if (selected.length < 2) return selected;
  const groupBase = selected[0].group_index;
  const benchmarkBase = selected[0].benchmark_index;
  if (groupBase <= 0 || benchmarkBase <= 0) return selected;
  return selected.map((point) => ({
    ...point,
    group_index: Math.round((point.group_index / groupBase) * 1000000) / 10000,
    benchmark_index: Math.round((point.benchmark_index / benchmarkBase) * 1000000) / 10000
  }));
}
