"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { MarketOverview, Opportunities, Groups } from "./home-dashboard";
import { Panel, shortDate, number, TextLink } from "./home-ui";
import { TrendingUp, Layers3, ArrowUpRight, ChevronDown } from "lucide-react";
import { useProductUi } from "@/components/ui/ui-mode-provider";
import { GlossaryLabel } from "@/components/ui/explanation";
import { MarketStrip } from "./overview";
import journal from "../market/market-journal.module.css";
import s from "./home-journal.module.css";

export function BetaHomeDashboard() {
  const product = useProductUi();
  const query = useQuery({ queryKey: ["beta-home"], queryFn: api.betaHome, staleTime: 60_000 });
  if (query.isLoading) return <p aria-busy="true">Marktdaten laden …</p>;
  if (!query.data) return <p role="alert">Marktdaten derzeit nicht verfügbar. <button className="app-button" onClick={() => query.refetch()}>Erneut versuchen</button></p>;
  const data = query.data;
  const { session, breadth, volatility } = data.market;
  if (product) return <div className={`${journal.homeBoard} ${s.theme} space-y-4`}>
    <h1 className="sr-only">Beta-Startseite</h1>
    <div className={`${s.dateline} flex flex-wrap gap-3 justify-between`}>
      <p className="flex flex-wrap gap-x-4">
        <span>{session?.phase === "open" ? "US-Handel läuft" : session?.phase === "closed" ? "US-Handel geschlossen" : "Handelsstatus fehlt"}</span>
        <time>Letzter Handelstag {shortDate(session?.last_completed_as_of)}</time>
      </p>
      <Link href="/glossary">Begriffe nachschlagen →</Link>
    </div>
    {query.isError && <p role="alert" className="app-notice">Aktualisierung fehlgeschlagen. Letzter geladener Stand. <button onClick={() => query.refetch()}>Erneut versuchen</button></p>}
    <MarketStrip market={data.market} beta/>
    <div className={s.context}>
      <div><b>{number(breadth?.pct_above_50sma,1)} %</b> der Aktien über dem 50-Tage-Durchschnitt <small>{shortDate(breadth?.as_of)}</small></div>
      <div><GlossaryLabel text="VIX"/> <b>{number(volatility?.close,2)}</b> <small>{shortDate(volatility?.as_of)} {volatility?.status === "stale" && "· veraltet"}</small></div>
      <TextLink href="/market">Marktanalyse öffnen</TextLink>
    </div>
    <details className={s.marketDetails}>
      <summary>Wie kommen die Marktampeln zustande?<ChevronDown size={16}/></summary>
      <MarketOverview data={data}/>
    </details>
    <div className="grid gap-4 xl:grid-cols-2">
      <Panel icon={TrendingUp} title="Top-3-Aktien des Tages" action={<TextLink href="/stocks#top-daily">Tagesauswahl</TextLink>}>
        {!data.opportunities.length ? <Opportunities data={data}/> : <>
          <p className={s.legend}>Nach Tagesauswahl-Score · Aktie für die Analyse öffnen</p>
          {data.opportunities.map(row => <Link className={s.pick} key={row.ticker} href={"/stocks/" + encodeURIComponent(row.ticker)}>
            <div>
              <strong>{row.ticker} <ArrowUpRight size={15}/></strong>
              <p>{row.name}</p>
              <p>Qualität {number(row.quality_score)} · RS-Rating {number(row.rs_rating)}</p>
              {row.reasons[0] && <p>{row.reasons.find(r => !/^(Gesamtscore|Technischer Score|RS \d)/.test(r)) || row.reasons[0]}</p>}
              {row.overall_status === "limited" && <p>Bewertung eingeschränkt</p>}
            </div>
            <span className={s.gauge} aria-label={"Tagesauswahl-Score " + number(row.daily_opportunity_score,1)}>
              <svg viewBox="0 0 42 42" aria-hidden="true">
                <circle cx="21" cy="21" r="18" stroke="var(--home-rule)"/>
                <circle cx="21" cy="21" r="18" stroke="currentColor" pathLength="100" strokeDasharray={row.daily_opportunity_score + " 100"}/>
              </svg>
              {number(row.daily_opportunity_score,1)}
            </span>
          </Link>)}
        </>}
      </Panel>
      <Panel icon={Layers3} title="Führende Branchen" action={<TextLink href="/industry-groups">Rangliste</TextLink>}>
        {!data.industry_groups.length ? <Groups data={data}/> : <>
          <p className={s.legend}>Relative Stärke und Rangänderung über 20 Stände · {shortDate(data.industry_groups_as_of)}</p>
          {data.industry_groups.map(row => <Link className={s.industry} key={row.code} href={"/industry-groups/" + encodeURIComponent(row.code)}>
            <span>{row.rank}</span>
            <div>{row.name}<progress max="100" value={row.rs_score ?? 0} aria-label="Relative Stärke"/></div>
            <b>{number(row.rs_score)}</b>
            <span data-tone={!row.rank_change_20d ? "neutral" : row.rank_change_20d > 0 ? "good" : "bad"}>
              {row.rank_change_20d == null ? "–" : row.rank_change_20d === 0 ? "=" : (row.rank_change_20d > 0 ? "↑ " : "↓ ") + Math.abs(row.rank_change_20d)}
            </span>
          </Link>)}
        </>}
      </Panel>
    </div>
    <p className={s.legend}>Indexkurse von Yahoo Finance können verzögert sein. Tagesänderung gegenüber dem vorherigen bestätigten Schlusskurs.</p>
  </div>;
  return <div className="space-y-5">
    <h1 className="sr-only">Beta-Startseite</h1>
    <p className="text-xs text-[#687386]">Gemeinsame Marktdaten · Stand {shortDate(data.market.session?.last_completed_as_of)} · Ansicht {new Date(data.generated_at).toLocaleString("de-DE")}</p>
    <MarketOverview data={data} />
    <div className="grid gap-5 lg:grid-cols-2">
      <Panel icon={TrendingUp} title="Top-3-Aktien des Tages"><Opportunities data={data} /></Panel>
      <Panel icon={Layers3} title="Führende Industry Groups"><Groups data={data} /></Panel>
    </div>
    <nav aria-label="Analysefunktionen" className="flex flex-wrap gap-3 text-sm font-semibold text-[#0f766e]">
      {[["/market", "Marktübersicht"], ["/sectors", "Sektoren"], ["/industry-groups", "Industry Groups"], ["/stocks", "Aktien suchen und vergleichen"], ["/sell-check", "Aktie frei prüfen"], ["/glossary", "Glossar"]].map(([href, label]) => <Link key={href} href={href}>{label} →</Link>)}
    </nav>
  </div>;
}
