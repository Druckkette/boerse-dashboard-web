import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, CalendarDays, ChevronRight, CircleCheck, ClipboardList, ScanSearch, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api/client";
import { DayChange } from "@/features/portfolio/day-change";
import type { HomeDashboard } from "@/lib/types/api";
import { powerTrendPresentation } from "../market/powertrend-card";
import { indexQuoteLabel, marketTone, number, signedPercent, shortDate } from "./home-ui";
import { Spark, ValueChart } from "./overview-chart";
import s from "./overview.module.css";

function usePrices(ticker: string) {
  return useQuery({
    queryKey: ["overview-prices", ticker, "1m"],
    queryFn: () => api.stockPrices(encodeURIComponent(ticker), "1m"),
    staleTime: 300_000, refetchInterval: 300_000, retry: false,
  }).data;
}

export function WatchPrice({ ticker }: { ticker: string }) {
  const history = usePrices(ticker);
  if (!history?.points.length) return null;
  return <span className={s.price}>
    <span>{history.name}<small>{number(history.last_close, 2)} {history.currency} · {shortDate(history.last_date)} {history.data_status !== "fresh" && "· prüfen"}</small></span>
    <span data-tone={!history.change_pct ? "neutral" : history.change_pct > 0 ? "good" : "bad"}>{signedPercent(history.change_pct, 2)}<small>1 Monat</small></span>
    <Spark values={history.points.map(p => p.close)} label={ticker + " · 1 Monat"}/>
  </span>;
}

function IndexHistory({ ticker }: { ticker: string }) {
  const history = usePrices(ticker);
  if (history?.data_status !== "fresh" || history.points.length < 2) return null;
  return <span className={s.history}>
    <Spark values={history.points.map(p => p.close)} label={ticker + " · 1 Monat"}/>
    <small>1 Monat</small>
  </span>;
}

export function MarketStrip({ market, beta = false }: { market: HomeDashboard["market"]; beta?: boolean }) {
  return <section id="marktlage" aria-label="Marktlage" className={s.board}>
    <h2 className="sr-only">Marktlage</h2>
    <div className={s.indices}>
      {market.indices.map(index => {
        const q = index.quote;
        const change = q ? q.change_pct : index.change_pct;
        const status = q?.status ?? index.status;
        const available = index.phase_status === "available";
        const tone = available ? marketTone(index.phase) : "warning";
        const power = available && index.powertrend?.enabled && powerTrendPresentation(index.powertrend.state);
        return <Link key={index.ticker} className={s.index} href={"/market?ticker=" + encodeURIComponent(index.ticker)}>
          <div className={s.name}><span>{index.label || index.ticker}{index.label && index.label !== index.ticker && <span className="ml-2 inline-block font-mono text-xs font-medium">{index.ticker}</span>}</span><ArrowUpRight size={15}/></div>
          <div className={s.quote}>
            <strong>{number(q?.price ?? index.close, 2)}</strong>
            <span className={s.change} data-tone={!change ? "neutral" : change > 0 ? "good" : "bad"}>{signedPercent(change)}<span className={s.period}> · 1 Tag</span></span>
          </div>
          {beta && available && <span className={s.lights} data-tone={tone} aria-hidden="true"><i/><i/><i/></span>}
          {!beta && <IndexHistory ticker={index.ticker}/>}
          <div className={s.phase} data-tone={tone}>
            <i/>{available ? index.phase_label?.replace(/^(ROT|GRÜN|GELB)\s*[-–]\s*/, "") || "Phase fehlt" : "Ampelstand prüfen"}
            {power && index.powertrend?.state !== "off" && " · " + power.label}
          </div>
          <small className={s.stamp} data-status={status}>
            {indexQuoteLabel(q, index.as_of)}{status === "stale" && " · veraltet"}{status === "partial" && " · Vergleich fehlt"}{status === "missing" && " · Kurs fehlt"}
          </small>
        </Link>;
      })}
    </div>
    {(!market.indices.length || market.status === "partial" || market.status === "missing") &&
      <p data-tone="warning">{market.summary || "Marktdaten unvollständig"}</p>}
  </section>;
}

const ranges = [[30, "1 M"], [90, "3 M"], [180, "6 M"], [365, "1 J"]] as const;

export function Overview({ data }: { data: HomeDashboard }) {
  const [days, setDays] = useState<number>(90);
  const snapshot = useQuery({ queryKey: ["portfolio-snapshot"], queryFn: api.portfolioSnapshot, refetchInterval: 60_000 });
  const p = snapshot.data;
  const blocked = p?.data_quality_status === "blocked";
  const hasPositions = !!p?.positions.length;
  const curve = useQuery({
    queryKey: ["overview-curve", days], queryFn: () => api.portfolioCurve({ days }),
    staleTime: 300_000, refetchInterval: 300_000, enabled: hasPositions && !blocked,
  });
  const missing = p?.stop_coverage_total && p.stop_coverage_count != null && !snapshot.isError && !blocked
    ? p.stop_coverage_total - p.stop_coverage_count : null;
  const count = data.errors.includes("sell") ? null : data.review_positions_count;
  const actions = data.portfolio_alerts?.filter(row => row.category === "action").length;
  const earnings = data.earnings?.rows.filter(row => row.scopes.includes("portfolio") && row.days_until >= 0 && row.days_until < 14)
    .sort((a,b) => a.days_until - b.days_until)[0];
  const empty = p && !hasPositions && !blocked;
  return <div className={s.board}>
    <MarketStrip market={data.market}/>
    <div className={s.pair}>
      <section id="mein-depot" className={s.depot}>
        <div className={s.heading}>
          <h2><Link href="/portfolio">Mein Depot <ArrowUpRight size={17}/></Link></h2>
          {hasPositions && !blocked && <div className={s.ranges} role="group" aria-label="Zeitraum des Depotverlaufs">
            {ranges.map(([n, label]) => <button key={n} type="button" aria-label={n + " Tage"}
              aria-pressed={days === n} onClick={() => setDays(n)}>{label}</button>)}
          </div>}
        </div>
        {p && (p.data_quality_status !== "trusted" || snapshot.isError) && <Link href="/jobs#data-quality" data-tone="warning">Datenqualität prüfen →</Link>}
        {snapshot.isLoading ? <p role="status">Depot wird geladen …</p> :
          !p || blocked ? <div role="alert">Depotwert nicht verfügbar. <button onClick={() => snapshot.refetch()}>Erneut versuchen</button></div> :
          <>
            <div className={s.total}>{number(p.total_value, 2)} <span>{p.currency}</span></div>
            <DayChange data={p} />
            {empty && <p className={s.empty}>Noch keine offenen Positionen. <Link href="/portfolio#depotverwaltung">Erste Position erfassen</Link> oder <Link href="/portfolio/imports">Depot importieren</Link></p>}
            {hasPositions && (curve.data ? <ValueChart key={days} curve={curve.data} currency={p.currency}/> :
              <p className={s.unavailable} role="status">{curve.isLoading ? "Verlauf wird geladen …" : "Verlauf nicht verfügbar."}</p>)}
            {hasPositions && curve.isError && <button onClick={() => curve.refetch()}>Verlauf erneut laden</button>}
          </>}

        {hasPositions && !blocked && <Link className={s.performance} href="/portfolio/performance">Performance <ChevronRight size={14}/></Link>}
      </section>
      <section className={s.actions}>
        <h2 id="handlungsbedarf" tabIndex={-1}>Handlungsbedarf</h2>
        <Link href={missing ? "/portfolio?filter=missing-stop#positionen" : "/portfolio#positionen"}>
          <span data-tone={missing ? "bad" : missing === 0 ? "good" : "neutral"}>{missing === 0 ? <CircleCheck/> : <ShieldAlert/>}</span>
          <div>{missing == null ? "Stopp-Abdeckung prüfen" : missing === 0 ? "Alle Stopps gesetzt" : missing === 1 ? "1 Stopp fehlt" : missing + " Stopps fehlen"}
            <small>{missing ? "Positionen ohne Stopp ansehen" : "Depotpositionen ansehen"}</small></div><ChevronRight/>
        </Link>
        <Link href="/sell-monitor">
          <span data-tone={count === 0 ? "good" : "warning"}><ScanSearch/></span>
          <div>{count == null ? "Status prüfen" : count === 0 ? "Keine offenen Prüfungen" : count === 1 ? "1 Position prüfen" : count + " Positionen prüfen"}
            <small>{count && actions ? actions + (actions === 1 ? " Hinweis" : " Hinweise") + " mit Handlungsbedarf" : "Verkaufsmonitor öffnen"}</small></div><ChevronRight/>
        </Link>
        <a href="#termine">
          <span data-tone="info"><CalendarDays/></span>
          <div>Nächste Quartalszahlen<small>{!data.earnings || data.earnings.status === "error" ? "Termine prüfen" :
            earnings ? earnings.ticker + " · " + shortDate(earnings.date) : "Keine Einträge für die nächsten 14 Tage"}</small></div><ChevronRight/>
        </a>
        <a className={s.more} href="#aufgaben"><ClipboardList size={16}/> Aufgaben und Pläne <ChevronRight/></a>
      </section>
    </div>
  </div>;
}
