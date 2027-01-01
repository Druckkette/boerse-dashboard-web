import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { StatusChip } from "@/components/ui/status-chip";
import type { HomeDashboard as HomeData } from "@/lib/types/api";
import { cycleEventLabels } from "../market/market-journal-presentation";
import { PowerTrendBadge, powerTrendDescription } from "../market/powertrend-card";
import { indexQuoteLabel, marketTone, number, shortDate, signedPercent } from "./home-ui";

export function IndexCard({ index }: { index: HomeData["market"]["indices"][number] }) {
  const current = index.phase_status === "available";
  const quote = index.quote;
  const change = quote ? quote.change_pct : index.change_pct;
  const tone = current ? marketTone(index.phase) : "neutral";
  const border = tone === "good" ? "border-t-[#138a57]" : tone === "bad" ? "border-t-[#c2413b]" : tone === "warning" ? "border-t-[#b7791f]" : "border-t-[#94a3b8]";
  const returnTone = change == null ? "text-[#687386]" : change >= 0 ? "text-[#138a57]" : "text-[#c2413b]";
  return <Link href={`/market?ticker=${encodeURIComponent(index.ticker)}`} className={`group rounded-xl border border-[#e3e8ef] border-t-[3px] bg-[#fbfcfd] p-4 transition hover:bg-white hover:shadow-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0f766e] ${border}`}>
    <div className="flex items-center justify-between gap-2"><h3 className="text-sm font-semibold text-[#172033]">{index.label || index.ticker}{index.label && index.label !== index.ticker && <span className="ml-2 font-mono text-xs font-medium text-slate-500">{index.ticker}</span>}</h3><ArrowUpRight size={15} className="shrink-0 text-[#94a3b8] group-hover:text-[#0f766e]" /></div>
    <div className="mt-3 flex flex-wrap gap-2"><StatusChip tone={tone}>{index.phase_label || "Phase fehlt"}</StatusChip>{current && index.powertrend?.enabled && <PowerTrendBadge powertrend={index.powertrend} />}</div>
    <div className="mt-4 flex flex-wrap items-baseline justify-between gap-2"><span className="text-xl font-semibold tabular-nums text-[#172033]">{number(quote?.price ?? index.close, 2)}</span><span className={`text-sm font-semibold tabular-nums ${returnTone}`}>{signedPercent(change)}</span></div>
    <p className="mt-2 text-[11px] leading-5 text-[#687386]">{indexQuoteLabel(quote, index.as_of)} · zum vorherigen bestätigten Schlusskurs</p>
    {index.phase_as_of && <p className="mt-1 text-[11px] text-[#687386]">Ampelbasis: Schlusskurs {shortDate(index.phase_as_of)}</p>}
    {current && index.trend_quality && <p className="mt-2 text-xs text-[#475569]">Trendqualität · {index.trend_quality.passed_count}/{index.trend_quality.total_count} · {index.trend_quality.label}</p>}
    {current && index.active_dist_count != null && <p className="mt-1 text-[11px] text-[#687386]">Distribution im Aufwärtszyklus: {index.active_dist_count}</p>}
    {current && index.ruleset_version && <p className="mt-1 text-[11px] text-[#687386]">Eigene Regeln · {index.ruleset_version}</p>}
    {!current && <p className="mt-1 text-xs text-[#b7791f]">{index.phase_status === "stale" ? `Ampelstand ${shortDate(index.phase_as_of)} · veraltet` : index.phase_status === "partial" ? "Ampel: unvollständige Kursdaten" : "Ampel noch nicht verfügbar"}</p>}
    {current && index.powertrend?.enabled && index.powertrend.state !== "off" && <p className="mt-2 text-[11px] leading-4 text-[#687386]">{powerTrendDescription(index.powertrend)}</p>}
    {current && index.last_changed_at && <p className="mt-2 text-xs text-[#475569]">Letzter Phasenwechsel · {shortDate(index.last_changed_at)}{index.last_change_reason && ` · ${index.last_change_reason}`}</p>}
    {current && index.last_cycle_event && <p className="mt-1 text-xs text-[#475569]">{cycleEventLabels[index.last_cycle_event.kind]} · {shortDate(index.last_cycle_event.date)}</p>}
    {(quote?.status ?? index.status) === "partial" && <p className="mt-1 text-xs text-[#b7791f]">Vorheriger Schlusskurs fehlt</p>}
    {(quote?.status ?? index.status) === "stale" && <p className="mt-1 text-xs text-[#b7791f]">Kursstand veraltet</p>}
  </Link>;
}

