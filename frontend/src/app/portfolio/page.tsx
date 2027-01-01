"use client";
import { GlossaryText, GlossaryLabel } from "@/components/ui/explanation";


import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useProductUi } from "@/components/ui/ui-mode-provider";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowDown, CalendarDays, ChevronDown, CircleAlert, RefreshCw, ShieldAlert, Upload } from "lucide-react";
import { Activity, useEffect, useMemo, useState, type ReactNode } from "react";
import { KpiCard } from "@/components/ui/kpi-card";
import { BuyStrengthPanel } from "@/features/portfolio/buy-strength-panel";
import { PortfolioCurvePanel } from "@/features/portfolio/portfolio-curve-panel";
import { PortfolioManagementPanel } from "@/features/portfolio/portfolio-management-panel";
import { PositionTable } from "@/features/portfolio/position-table";
import { DayChange } from "@/features/portfolio/day-change";
import { PortfolioOverview } from "@/features/portfolio/portfolio-overview";
import { berlinDate } from "@/lib/date";
import { earningsWindow, portfolioEarnings, matchesPositionFilter, type PositionFilter } from "@/features/portfolio/depot-review";
import { JournalNavigation } from "@/features/market/journal-navigation";
import journal from "@/features/market/market-journal.module.css";
import styles from "@/features/portfolio/portfolio-journal.module.css";
import { api } from "@/lib/api/client";
import { deskApi } from "@/lib/desk";
import { localizeKpiDetail, localizeKpiValue } from "@/lib/kpi-format";
import type { KpiCard as KpiItem, PortfolioSnapshot } from "@/lib/types/api";
import { QueryState } from "@/components/ui/query-state";
import { PortfolioAnalysisPanel } from "@/features/portfolio/portfolio-analysis-panel";

const primaryMetrics = [
  { source: "Depotwert", label: "Depotwert" },
  { source: "Cashquote", label: "Cashquote" },
  { source: "Unrealisiert", label: "Offenes Ergebnis" },
  { source: "Stop-Abdeckung", label: "Stopps gesetzt" },
];

const depotLinks = [
  { href: "#positionen", label: "Positionen" },
  { href: "#depotverlauf", label: "Verlauf" },
  { href: "#depotanalyse", label: "Depotanalyse" },
  { href: "#depotverwaltung", label: "Verwaltung" },
] as const;
const reviewItems = [
  { filter: "missing-stop", label: "Ohne Stopp", icon: ShieldAlert },
  { filter: "quotes", label: "Kurse prüfen", icon: CircleAlert },
  { filter: "earnings", label: "Quartalszahlen · 7 Tage", icon: CalendarDays },
] as const;

import {useStudio} from "@/components/ui/ui-mode-provider";
import {DepotTitle} from "@/components/studio/overview";
import {Positions} from "@/components/studio/positions";
import {useStudioOptions} from "@/components/studio/shell";
export default function PortfolioPage() {
  const studio=useStudio();
  const {prefs}=useStudioOptions();
  const product = useProductUi();
  const params = useSearchParams();
  const [filter, setFilter] = useState<PositionFilter>(
    product && params.get("filter") === "missing-stop" ? "missing-stop" : "all"
  );
  const [positionSearch, setPositionSearch] = useState("");
  const [analysisOpen, setAnalysisOpen] = useState(false);
  const query = useQuery({ queryKey: ["portfolio-snapshot"], queryFn: api.portfolioSnapshot, staleTime: 30_000, refetchInterval: 60_000 });
  const { data } = query;
  const hasData = Boolean(data);
  useEffect(()=>{
    if(!studio||!hasData||prefs.hidden)return;
    const jump=()=>{
      const id=location.hash.slice(1);
      if(!["position-erfassen","depotanalyse","depotverwaltung","positionen","depotverlauf"].includes(id))return;
      if(id==="depotanalyse")setAnalysisOpen(true);
      if(id==="position-erfassen")document.getElementById(id)?.setAttribute("open","");
      requestAnimationFrame(()=>document.getElementById(id)?.scrollIntoView());
    };
    jump();
    window.addEventListener("hashchange",jump);
    return ()=>window.removeEventListener("hashchange",jump);
  },[studio,hasData,prefs.hidden]);
  const calendar = useQuery({
    queryKey: ["desk-calendar", earningsWindow, "portfolio"],
    queryFn: () => deskApi.calendar(earningsWindow, "portfolio"),
    enabled: Boolean(data?.positions.length), staleTime: 60_000, refetchInterval: 300_000,
  });
  const today = berlinDate();
  const { ordered, week: earningsByTicker } = useMemo(
    () => portfolioEarnings(data?.positions ?? [], calendar.data?.rows ?? [], today),
    [data?.positions, calendar.data, today],
  );
  const overview = data && <PortfolioOverview data={data} hidden={studio && prefs.hidden}
    events={ordered} today={today} loading={calendar.isLoading} failed={calendar.isError}
    note={calendar.data?.coverage_note} retry={() => void calendar.refetch()} />;
  const reviewCounts = reviewItems.map(({ filter: target }) => data?.positions.filter(position => matchesPositionFilter(position, target, earningsByTicker)).length ?? 0);
  const afterHoursMutation = useMutation({ mutationFn: api.portfolioAfterHours });
  const afterHoursByTicker = useMemo(() => new Map(
    afterHoursMutation.data?.positions.map((position) => [position.ticker, position]) ?? []
  ), [afterHoursMutation.data]);

  const loadState = product && query.isLoading && !data
    ? <p role="status" className={styles.loading}>Depot wird geladen …</p>
    : <QueryState loading={query.isLoading} error={query.error} hasData={Boolean(data)} onRetry={() => query.refetch()} />;
  const afterHours = (
      <section className={product ? styles.afterHours : "rounded-[14px] border border-[#e3e8ef] bg-white p-4 shadow-[0_5px_18px_rgba(15,23,42,0.05)]"}>
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-base font-semibold">After Market</h2>
            <p className="mt-0.5 text-xs leading-5 text-[#687386]">Nachbörsliche Kurse deiner offenen Positionen von Yahoo Finance. Abruf auf Anforderung.</p>
          </div>
          <button
            className={product ? styles.action : "inline-flex h-9 items-center justify-center gap-2 rounded-[10px] border border-[#b7ddd6] bg-[#e8f4f2] px-3 text-sm font-semibold text-[#0f766e] transition hover:border-[#0f766e] disabled:cursor-not-allowed disabled:opacity-60"}
            disabled={afterHoursMutation.isPending || !data?.positions.length}
            type="button"
            onClick={() => afterHoursMutation.mutate()}
          >
            <RefreshCw className={afterHoursMutation.isPending ? "animate-spin" : ""} size={16} />
            {afterHoursMutation.isPending ? "Kurse werden geladen …" : "After Market aktualisieren"}
          </button>
        </div>
        {afterHoursMutation.data ? (
          <div className="mt-3 grid gap-2 md:grid-cols-3" role="status">
            <AfterHoursMetric
              label="Depotbewegung After Market"
              value={`${signedNumber(afterHoursMutation.data.total_after_hours_change)} ${afterHoursMutation.data.currency}`}
              tone={afterHoursMutation.data.total_after_hours_change >= 0 ? "good" : "bad"}
            />
            <AfterHoursMetric
              label="Depotbewegung %"
              value={`${signedNumber(afterHoursMutation.data.total_after_hours_change_pct, 2)}%`}
              tone={afterHoursMutation.data.total_after_hours_change_pct >= 0 ? "good" : "bad"}
            />
            <AfterHoursMetric
              label="Aktualisiert"
              value={new Date(afterHoursMutation.data.as_of).toLocaleString("de-DE")}
              tone="neutral"
              detail={`${afterHoursMutation.data.available_count}/${afterHoursMutation.data.positions_count} Positionen mit After-Hours-Kurs`}
            />
          </div>
        ) : null}
        {afterHoursMutation.error ? (
          <div role="alert" className="mt-3 rounded-[10px] border border-[#f0b9b5] bg-[#fff0ef] p-3 text-sm text-[#c2413b]">
            {afterHoursMutation.error instanceof Error
              ? afterHoursMutation.error.message
              : "After-Market-Kurse konnten nicht geladen werden."}
          </div>
        ) : null}
      </section>
  );

  if (!product) return <div className="space-y-4">
    {loadState}
    <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4 2xl:grid-cols-7">
      {data?.kpis.filter(item => item.label !== "Gewinn/Verlust zum Vortagsschluss").map(item => <KpiCard key={item.label} item={item} />)}
    </div>
    {data && <DayChange data={data} />}
    {overview}
    {afterHours}
    {data && <>
      <PortfolioCurvePanel />
      <PortfolioAnalysisPanel />
      <BuyStrengthPanel />
      <PositionTable positions={data.positions} afterHoursByTicker={afterHoursByTicker} />
      <PortfolioManagementPanel positions={data.positions} />
    </>}
  </div>;

  return <div className={`${journal.homeBoard} ${styles.board}`}>
    {loadState}
    {studio?<DepotTitle data={data}/>:<section className={`${journal.journal} ${styles.hero}`} aria-labelledby="depot-title">
      <header className={styles.header}>
        <div>
          <h1 id="depot-title" className={styles.title}>Mein Depot</h1>
          {data && <p className={journal.muted}>{data.positions.length} offene {data.positions.length === 1 ? "Position" : "Positionen"}{data.currency ? ` · Basiswährung ${data.currency}` : ""}</p>}
        </div>
        <div className={styles.actions}>
          <Link href="/portfolio/performance" className={styles.action}>Performance vergleichen</Link>
          <Link href="/portfolio/imports" className={`${styles.action} ${styles.primary}`}><Upload size={16} aria-hidden="true" /> TR-Export importieren</Link>
        </div>
      </header>
      {data && <DepotMetrics data={data} />}
    </section>}
    {overview}
    {data && <>
      {studio?<><Positions key={params.get("filter")??"all"} data={data} initial={params.get("filter")==="missing-stop"?"missing-stop":"all"} earnings={earningsByTicker} onChange={setFilter}/>
      <Activity mode={prefs.hidden?"hidden":"visible"}><DepotDisclosure title="Alle Spalten und Risikokennzahlen" detail="Positionen im Detail, nachbörsliche Kurse und Status">
      <PositionTable positions={data.positions} afterHoursByTicker={afterHoursByTicker} earnings={earningsByTicker} filter={filter} onFilterChange={setFilter} search={positionSearch} onSearchChange={setPositionSearch}/>
      </DepotDisclosure></Activity></>:<>
      <JournalNavigation label="Depot Bereiche" links={depotLinks} onNavigate={(href) => { if (href === "#depotanalyse") setAnalysisOpen(true); }} />
      <section className={`${journal.journal} ${styles.todayReview}`} aria-labelledby="depot-review">
        <h2 id="depot-review">Heute prüfen</h2>
        <div className={styles.reviewLinks}>
          {reviewItems.map(({ filter: target, label, icon: Icon }, index) => {
            const count = reviewCounts[index];
            return count > 0 && <a key={target} href="#positionen" onClick={() => { setPositionSearch(""); setFilter(target); }} className={styles.reviewLink}>
              <Icon size={16} aria-hidden="true" /><span>{target === "missing-stop" ? `${count} ${count === 1 ? "Position" : "Positionen"} ohne Stopp` : `${label} (${count})`}</span><ArrowDown size={14} aria-hidden="true" />
            </a>;
          })}
          {data.positions.length > 0 && (calendar.isLoading || calendar.isError || calendar.data?.coverage_note) && <p className={journal.muted}>{calendar.isLoading ? "Quartalstermine werden geladen …" : calendar.isError ? "Quartalstermine derzeit nicht verfügbar." : calendar.data?.coverage_note}</p>}
          {!reviewCounts.some(Boolean) && !calendar.isLoading && !calendar.isError && !calendar.data?.coverage_note && <p className={journal.muted}>Keine offenen Prüfpunkte in dieser Auswahl.</p>}
        </div>
      </section>
      <PositionTable positions={data.positions} afterHoursByTicker={afterHoursByTicker} earnings={earningsByTicker} filter={filter} onFilterChange={setFilter} search={positionSearch} onSearchChange={setPositionSearch} />
      </>}
      <Activity mode={studio&&prefs.hidden?"hidden":"visible"}>
      <section id="depotverlauf" className={`${journal.journal} ${styles.chapter}`} aria-label="Depotverlauf">
        <PortfolioCurvePanel onOpenAnalysis={() => setAnalysisOpen(true)} />
      </section>
      <section id="depotanalyse" className={`${journal.journal} ${styles.chapter}`} aria-label="Depotanalyse und Kennzahlen">
        <PortfolioAnalysisPanel open={analysisOpen} onOpenChange={setAnalysisOpen} />
        <DepotDisclosure title="Stärke nach Kauf" detail="Entwicklung und Prüfpunkte für neue Positionen."><BuyStrengthPanel /></DepotDisclosure>
        <DepotDisclosure title="Weitere Kennzahlen & After Market" detail="Cashquote, Risikowerte und nachbörsliche Kurse.">
          <dl className={`${styles.metrics} ${styles.extraMetrics}`}>{data.kpis.filter(item => item.label !== "Positionen" && item.label !== "Gewinn/Verlust zum Vortagsschluss" && !primaryMetrics.some(metric => metric.source === item.label)).map(item => <DepotMetric key={item.label} label={item.label} item={item} />)}</dl>
          {afterHours}
        </DepotDisclosure>
      </section>
      <section id="depotverwaltung" className={`${journal.journal} ${styles.chapter}`} aria-labelledby="depot-verwaltung">
        <header className={styles.header}>
          <div><p className={journal.eyebrow}>03 · Buchungen & Import</p><h2 id="depot-verwaltung" className={styles.title}>Depotverwaltung</h2></div>
          <Link className={styles.action} href="/portfolio/accounts">Weitere Depots</Link>
        </header>
        <div className={styles.body}><PortfolioManagementPanel positions={data.positions} /></div>
      </section>
    </Activity>
    </>}
  </div>;
}

function DepotMetrics({ data }: { data: PortfolioSnapshot }) {
  return <>
    <dl className={styles.metrics}>
      {primaryMetrics.map(metric => {
        const item = data.kpis.find(kpi => kpi.label === metric.source);
        return <DepotMetric key={metric.source} label={metric.label} item={item} />;
      })}
    </dl>
    <div style={{ paddingInline: "var(--depot-inset)" }}><DayChange data={data} /></div>
    {(data.data_quality_status === "blocked" || data.data_quality_status === "limited") && <div className={styles.review}>
      {data.data_quality_status === "blocked" && <span data-tone="bad">Einstand oder Kurs einzelner Positionen prüfen.</span>}
      {data.data_quality_status === "limited" && <span data-tone="warning"><GlossaryText text={"Für einzelne Positionen fehlen ATR- oder Beta-Daten."} /></span>}
    </div>}
  </>;
}

function DepotMetric({ label, item, detail = item?.detail }: { label: string; item?: KpiItem; detail?: string }) {
  return <div>
    <dt><GlossaryLabel text={label} /></dt>
    <dd className={styles.metricValue} data-tone={item?.tone ?? "neutral"}>{item ? localizeKpiValue(item.value) : "–"}</dd>
    {detail && <dd className={styles.metricDetail}>{localizeKpiDetail(detail)}</dd>}
  </div>;
}

function DepotDisclosure({ title, detail, children }: { title: string; detail: string; children: ReactNode }) {
  const [loaded, setLoaded] = useState(false);
  return <details className={styles.disclosure} onToggle={event => { if (event.currentTarget.open) setLoaded(true); }}>
    <summary><span><strong><GlossaryLabel text={title} /></strong><small>{detail}</small></span><ChevronDown size={17} aria-hidden="true" /></summary>
    {loaded && <div className={styles.body}>{children}</div>}
  </details>;
}

function AfterHoursMetric({
  label,
  value,
  tone,
  detail
}: {
  label: string;
  value: string;
  tone: "good" | "bad" | "neutral";
  detail?: string;
}) {
  const toneClass =
    tone === "good" ? "text-[#138a57]" : tone === "bad" ? "text-[#c2413b]" : "text-[#172033]";
  return (
    <div className="rounded-[10px] border border-[#e3e8ef] bg-[#f9fbfd] px-3 py-2.5">
      <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#687386]"><GlossaryLabel text={label} /></div>
      <div className={`mt-1 text-lg font-semibold tabular-nums ${toneClass}`}>{value}</div>
      {detail ? <div className="mt-0.5 text-[11px] leading-4 text-[#687386]">{detail}</div> : null}
    </div>
  );
}

function signedNumber(value: number, digits = 2) {
  return `${value >= 0 ? "+" : ""}${value.toLocaleString("de-DE", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits
  })}`;
}
