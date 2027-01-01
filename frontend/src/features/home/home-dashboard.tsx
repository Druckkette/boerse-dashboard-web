"use client";
import { GlossaryText, GlossaryLabel } from "@/components/ui/explanation";


import styles from "./home-journal.module.css";
import { StudioOverview } from "@/components/studio/overview";
import { HomeDashboard as JournalHome } from "../classic/home-dashboard";
import { useProductUi,useUiMode } from "@/components/ui/ui-mode-provider";
import { TodayTasks } from "@/features/desk/today-tasks";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseBusiness, Bookmark, CalendarDays, ClipboardList, Activity, Clock3, Layers3, LineChart, TrendingUp } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, useRef } from "react";
import { DayChange } from "@/features/portfolio/day-change";
import { StatusChip } from "@/components/ui/status-chip";
import { api } from "@/lib/api/client";
import type { HomeDashboard as HomeData, Tone } from "@/lib/types/api";
import { Overview } from "./overview";

import journal from "../market/market-journal.module.css";
import { IndexCard } from "./home-index-card";
import { HomeSystemStatus, HomeWatchlist } from "./home-personal";
import { HomeChanges, HomeEarnings, PortfolioAlerts } from "./home-sections";
import { Empty, HomeStatus, marketTone, number, Panel, shortDate, signedPercent, TextLink } from "./home-ui";

export function HomeDashboard() {
  return useUiMode().mode==="journal" ? <JournalHome/> : <Dashboard/>;
}
function Dashboard() {
  const studio=useUiMode().mode==="studio";
  const product = useProductUi();
  const query = useQuery({ queryKey: ["home-dashboard"], queryFn: api.home, staleTime: 30_000, refetchInterval: 60_000 });
  const [now, setNow] = useState(() => new Date());
  const [systemOpen, setSystemOpen] = useState(false);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  if (query.isLoading) return <HomeLoading />;
  if (query.error && !query.data) return <div className="dashboard-section" role="alert">Die Startseite konnte nicht geladen werden. <button type="button" className="font-semibold text-[var(--home-brand,#0f766e)]" onClick={() => query.refetch()}>Erneut versuchen</button></div>;
  if (!query.data) return null;
  const data = query.data;
  if(studio)return <>
    {query.isError&&<p role="alert">Aktualisierung fehlgeschlagen. Letzter bekannter Stand.</p>}
    <StudioOverview data={data} openStatus={()=>{
      setSystemOpen(true);
      requestAnimationFrame(()=>document.getElementById("systemstatus")?.scrollIntoView());
    }}>
      <div data-home-journal className={journal.homeBoard+" "+styles.theme}>
        <HomeSections data={data}/>
      </div>
    </StudioOverview>
    <div data-home-journal className={journal.homeBoard+" "+styles.theme}>
      <HomeSystemStatus open={systemOpen} onOpenChange={setSystemOpen}/>
    </div>
  </>;
  return <div data-home-journal={product || undefined} className={`space-y-5 ${product ? `${journal.homeBoard} ${styles.theme}` : ""}`}>
    {query.isError && <p role="alert" className="app-notice">Aktualisierung fehlgeschlagen. Angezeigt wird der letzte erfolgreich geladene Stand. <button type="button" onClick={() => query.refetch()}>Erneut versuchen</button></p>}
    <h1 className="sr-only">{product ? "Übersicht" : "Startseite"}</h1>
    <div className={`flex flex-wrap items-center justify-between gap-3 text-xs ${product ? `${styles.dateline}` : "text-[var(--home-muted,#687386)]"}`}>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span>{new Intl.DateTimeFormat("de-DE", { timeZone: "Europe/Berlin", weekday: "long", day: "2-digit", month: "long" }).format(now)}</span>
        <span className="inline-flex items-center gap-1.5"><Clock3 size={13} />{data.market.session?.phase === "open" ? "US-Handel läuft" : data.market.session?.phase === "closed" ? "US-Handel geschlossen" : "Handelsstatus fehlt"}</span>
        <span>Letzter Handelstag {shortDate(data.market.session?.last_completed_as_of)}</span>
      </p>
      {product && <a className={styles.jump} href="#handlungsbedarf">Prüfpunkte ↓</a>}
      <a href="#systemstatus" onClick={() => setSystemOpen(true)} className="rounded-full focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#0f766e]">Daten & Meldungen</a>
    </div>
    {product ? <>
      <Overview data={data}/>
      <HomeSections data={data}/>
    </> : <>
      <MarketOverview data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <PortfolioOverview data={data} journalMode={false} />
        <div id="termine" className="scroll-mt-28"><HomeEarnings calendar={data.earnings} /></div>
      </div>
      <HomeChanges changes={data.changes} failed={data.errors.includes("changes")} />
      <Research data={data}/>
      <HomeWatchlist data={data} />
    </>}
    <HomeSystemStatus open={systemOpen} onOpenChange={setSystemOpen} />
    {!!data.errors.length && <p role="status" className="text-xs leading-5 text-[var(--home-muted,#687386)]">Einige Bereiche konnten nicht vollständig geladen werden: {data.errors.map((key) => ({ market: "Markt", workspace: "Watchlist", data_quality: "Datenqualität", opportunities: "Tagesauswahl", portfolio: "Depot", sell: "Verkaufsmonitor", watchlist_assessments: "Watchlist-Bewertungen", industry_groups: "Branchen", earnings: "Earnings", changes: "Veränderungen" }[key] || "weitere Daten")).join(", ")}.</p>}
  </div>;
}

const sections = [
  ["veraenderungen", "Signale", Activity],
  ["watchlist", "Watchlist", Bookmark],
  ["termine", "Termine", CalendarDays],
  ["depotdetails", "Depotdetails", BriefcaseBusiness],
  ["recherche", "Recherche", TrendingUp],
  ["aufgaben", "Aufgaben", ClipboardList],
] as const;

function HomeSections({ data }: { data: HomeData }) {
  const [section, setSection] = useState("veraenderungen");
  const nav = useRef<HTMLElement>(null);
  useEffect(() => {
    function followHash() {
      const hash = location.hash.slice(1);
      if (!hash) return setSection("veraenderungen");
      if (!sections.some(([key]) => key === hash)) return;
      setSection(hash);
      requestAnimationFrame(() => {
        nav.current?.scrollIntoView({ block: "start" });
        nav.current?.querySelector<HTMLAnchorElement>('[aria-current]')?.focus({ preventScroll: true });
      });
    }
    followHash();
    window.addEventListener("hashchange", followHash);
    return () => window.removeEventListener("hashchange", followHash);
  }, []);
  return <div className={styles.workspace}>
    <nav ref={nav} className={styles.sections} aria-label="Bereiche der Übersicht">
      {sections.map(([key, name, Icon]) => <a href={"#" + key} key={key}
        aria-current={section === key ? "location" : undefined}>
        <Icon size={16} aria-hidden="true"/>{name}
        {key === "veraenderungen" && data.changes.length > 0 && <span>{data.changes.length}</span>}
      </a>)}
    </nav>
    {section === "veraenderungen" && <HomeChanges changes={data.changes} failed={data.errors.includes("changes")} />}
    {section === "watchlist" && <HomeWatchlist data={data}/>}
    {section === "termine" && <div id="termine"><HomeEarnings calendar={data.earnings}/></div>}
    {section === "depotdetails" && <PortfolioOverview data={data} journalMode/>}
    {section === "recherche" && <Research data={data}/>}
    {section === "aufgaben" && <div className={styles.panelBody} id="aufgaben"><TodayTasks data={data} listClassName={styles.taskList}/></div>}
  </div>;
}

function Research({ data }: { data: HomeData }) {
  return <Panel id="recherche" chapter="05 · Auswahl" icon={TrendingUp} title="Recherche" detail="Die Tagesauswahl und führende Branchen als Einstieg in die Aktienanalyse.">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <div><div className="mb-3 flex items-center justify-between"><h3 className={`text-xs font-semibold uppercase tracking-wider text-[var(--home-muted,#687386)] ${styles.subheading}`}>Top Aktien</h3><TextLink href="/stocks#top-daily">Tagesauswahl</TextLink></div><Opportunities data={data} /></div>
        <div className="lg:border-l lg:border-[var(--home-rule,#e3e8ef)] lg:pl-6"><div className="mb-3 flex items-center justify-between gap-2"><h3 className={`flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--home-muted,#687386)] ${styles.subheading}`}><Layers3 size={14} />Führende Branchen</h3><TextLink href="/industry-groups">Rangliste</TextLink></div><Groups data={data} /></div>
      </div>
    </Panel>;
}

export function MarketOverview({ data }: { data: Pick<HomeData, "market"> }) {
  return <Panel icon={LineChart} title="Marktlage" detail={`${data.market.logic === "ibd" ? "IBD" : "Buchlogik"} · Phasen aus abgeschlossenen Tageskerzen`} action={<StatusChip tone={marketTone(data.market.phase)}>{data.market.phase_label || "Marktstand fehlt"}</StatusChip>}>
    <div className="grid gap-3 md:grid-cols-3">{data.market.indices.map((index) => <IndexCard key={index.ticker} index={index} />)}</div>
    <p className="mt-3 text-[11px] text-[var(--home-muted,#687386)]">Indexkurse: automatischer Abruf alle 5 Minuten während des US-Handels und bis 2 Stunden danach. Yahoo Finance, Verzögerungen möglich.</p>
    <div className="mt-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-[var(--home-rule,#e3e8ef)] pt-3 text-xs text-[var(--home-muted,#687386)]">
      <p className="flex flex-wrap gap-x-5 gap-y-1"><span>Marktbreite: <b className="font-medium text-[var(--home-muted,#475569)]">{number(data.market.breadth?.pct_above_50sma, 1)} %</b> <GlossaryText text={" über 50-SMA"} />{data.market.breadth?.as_of && <> · {shortDate(data.market.breadth.as_of)}</>}</span><span><GlossaryText text={"VIX: "} /><b className="font-medium text-[var(--home-muted,#475569)]">{number(data.market.volatility?.close, 1)}</b>{data.market.volatility?.as_of && <> · {shortDate(data.market.volatility.as_of)}</>}</span></p>
      <TextLink href="/market">Marktanalyse öffnen</TextLink>
    </div>
    {data.market.status !== "available" && <p className="mt-3 text-xs text-[var(--home-warning,#b7791f)]">{data.market.summary || "Nicht alle Index-Ampeln sind aktuell verfügbar."}</p>}
  </Panel>;
}

function PortfolioOverview({ data, journalMode }: { data: HomeData; journalMode: boolean }) {
  const buys = useQuery({ queryKey: ["portfolio-buy-strength", 3], queryFn: () => api.portfolioBuyStrength({ weeks: 3 }), staleTime: 60_000, enabled: data.portfolio.positions_count > 0 });
  const snapshot = useQuery({ queryKey: ["portfolio-snapshot"], queryFn: api.portfolioSnapshot, refetchInterval: 60_000 });
  const p = data.portfolio;
  return <Panel id="depotdetails" chapter="02 · Portfolio" icon={BriefcaseBusiness} title={journalMode ? "Depotdetails" : "Mein Depot"} action={<TextLink href="/portfolio#positionen">Portfolio öffnen</TextLink>}>
    <dl className={`grid grid-cols-3 gap-3 ${styles.metrics}`}>
      <DepotMetric label="Positionen" value={String(p.positions_count)} />
      <DepotMetric label="Stop-Abdeckung" value={p.stop_coverage_total ? `${number((p.stop_coverage_count || 0) / p.stop_coverage_total * 100)} %` : "–"} />
      <DepotMetric label="Zu prüfen" value={String(data.review_positions_count)} tone={data.review_positions_count ? "warning" : "neutral"} />
    </dl>
    <div className="mt-4">
      {snapshot.data ? <DayChange data={snapshot.data} /> : <Empty text={snapshot.isLoading ? "Tagesvergleich wird geladen …" : "Tagesvergleich derzeit nicht verfügbar."} />}
    </div>
    <PortfolioAlerts alerts={data.portfolio_alerts || []} failed={data.errors.includes("sell")} />
    {!!snapshot.data?.positions.some(position => position.weight_pct > 25) && <div className="mt-4 rounded-xl bg-[var(--home-band,#fff8eb)] p-3 text-xs text-[var(--home-muted,#475569)]"><h3 className="font-semibold">Positionsrisiko · Gewichtung über 25 %</h3><div className="mt-2 flex flex-wrap gap-3">{snapshot.data.positions.filter(position => position.weight_pct > 25).map(position => <TextLink key={position.ticker} href={`/sell-monitor/${encodeURIComponent(position.ticker)}`}>{position.ticker} · {number(position.weight_pct, 1)} %</TextLink>)}</div></div>}
    <details className="mt-5 border-t border-[var(--home-rule,#e3e8ef)] pt-4"><summary className="cursor-pointer text-xs font-semibold text-[var(--home-muted,#475569)]">Stärke nach Kauf · letzte 3 Wochen</summary><div className="my-3"><TextLink href="/portfolio/buy-strength">Alle Käufe</TextLink></div>
      {buys.isLoading ? <Empty text="Kaufentwicklung wird geladen …" /> : buys.isError ? <Empty text="Kaufentwicklung derzeit nicht verfügbar." /> : !buys.data?.items.length ? <Empty text="Keine frischen Käufe im aktuellen Fenster." /> : <div className={`space-y-2 ${styles.rowList}`}>{buys.data.items.slice(0, 4).map((item) => <Link key={item.ticker} href={`/portfolio/buy-strength/${encodeURIComponent(item.ticker)}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#f7f9fb] px-3 py-2.5 text-xs"><span><b className="text-[var(--home-ink,#172033)]">{item.ticker}</b><span className="ml-2 text-[var(--home-muted,#687386)]">{item.age_days} Tage · {signedPercent(item.pnl_pct, 1)}</span></span><HomeStatus tone={item.status === "stark" ? "good" : item.status === "risk" ? "bad" : item.status === "watch" ? "warning" : "neutral"}>{item.status_label}</HomeStatus></Link>)}</div>}
    </details>
  </Panel>;
}
function DepotMetric({ label, value, tone }: { label: string; value: string; tone?: Tone }) {
  return <div><dt className="text-[11px] text-[var(--home-muted,#687386)]"><GlossaryLabel text={label} /></dt><dd className={`mt-1 text-xl font-semibold tabular-nums ${tone === "warning" ? "text-[var(--home-warning,#b7791f)]" : "text-[var(--home-ink,#172033)]"}`}>{value}</dd></div>;
}
export function Opportunities({ data }: { data: Pick<HomeData, "opportunities"> }) {
  if (!data.opportunities.length) return <Empty text="Die Tagesauswahl ist noch nicht verfügbar." />;
  return <div className={`divide-y divide-[var(--home-rule,#e8edf2)] ${styles.rowList}`}>{data.opportunities.map((row) => <div key={row.ticker} className="group flex gap-3 py-3 first:pt-0">
    <span className={`grid size-7 shrink-0 place-items-center rounded-lg bg-[#e8f4f2] text-xs font-semibold text-[var(--home-brand,#0f766e)] ${styles.rank}`}>{row.rank}</span>
    <div className="min-w-0 flex-1"><div className="flex flex-wrap items-start justify-between gap-x-3"><div><Link href={`/stocks/${encodeURIComponent(row.ticker)}`} className="text-sm font-semibold text-[var(--home-ink,#172033)] hover:underline">{row.ticker} →</Link><span className="ml-2 text-xs text-[var(--home-muted,#687386)]">{row.name}</span></div><span className={`shrink-0 text-sm font-semibold tabular-nums text-[var(--home-brand,#0f766e)] ${styles.number}`}>{number(row.daily_opportunity_score, 1)}<span className="ml-1 text-[10px] font-normal text-[var(--home-muted,#687386)]"><GlossaryLabel text="Tagesauswahl-Score" /></span></span></div><p className="mt-1 text-xs text-[var(--home-muted,#687386)]"><GlossaryLabel text="Qualität" /> {number(row.quality_score)} · <GlossaryLabel text="RS-Rating" /> {number(row.rs_rating)}</p><p className="mt-1.5 text-xs leading-5 text-[var(--home-muted,#475569)]">{row.reasons.find((reason) => !/^(Gesamtscore|Technischer Score|RS \d)/.test(reason)) || "Hohe Qualität und relative Stärke im gespeicherten Ranking."}</p></div>
  </div>)}</div>;
}
export function Groups({ data }: { data: Pick<HomeData, "industry_groups" | "industry_groups_as_of"> }) {
  if (!data.industry_groups.length) return <Empty text="Noch keine Branchen-Rangliste verfügbar." />;
  return <><div className={`divide-y divide-[var(--home-rule,#e8edf2)] ${styles.rowList}`}>{data.industry_groups.map((row) => <div key={row.code} className="flex items-center justify-between gap-3 py-2.5 first:pt-0 text-xs"><span className="min-w-0"><span className="mr-2 text-[var(--home-muted,#94a3b8)]">{row.rank || "–"}</span><Link href={`/industry-groups/${row.code}`} className="font-medium text-[var(--home-ink,#172033)] hover:underline">{row.name} →</Link><span className="ml-2 text-[var(--home-muted,#687386)]"><GlossaryLabel text="Group RS" /> {number(row.rs_score)}</span></span><span className={`shrink-0 tabular-nums ${styles.number} ${row.rank_change_20d == null || row.rank_change_20d === 0 ? "text-[var(--home-muted,#94a3b8)]" : row.rank_change_20d > 0 ? "text-[var(--home-good,#138a57)]" : "text-[var(--home-bad,#c2413b)]"}`}>{row.rank_change_20d == null ? "–" : row.rank_change_20d === 0 ? "=" : `${row.rank_change_20d > 0 ? "↑" : "↓"} ${Math.abs(row.rank_change_20d)}`}</span></div>)}</div><p className="mt-3 text-[11px] text-[var(--home-muted,#94a3b8)]">Stand {shortDate(data.industry_groups_as_of)} · Rangänderung über 20 gespeicherte Stände</p></>;
}
function HomeLoading() {
  return <div className="space-y-5" aria-busy="true" aria-label="Startseite wird geladen"><div className="h-52 animate-pulse rounded-2xl bg-[#e9eef3]" /><div className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">{[1, 2].map((item) => <div className="h-72 animate-pulse rounded-2xl bg-[#e9eef3]" key={item} />)}</div></div>;
}
