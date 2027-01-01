import { useId } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, ChevronRight, Search, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api/client";
import { DayChange } from "@/features/portfolio/day-change";
import type { HomeDashboard } from "@/lib/types/api";
import { powerTrendPresentation } from "../market/powertrend-card";
import { indexQuoteLabel, marketTone, number, signedPercent, shortDate } from "./home-ui";
import s from "./overview.module.css";

function Spark({ values, label }: { values: (number | null)[], label: string }) {
  const id = useId();
  const valid = values.filter((x): x is number => x !== null && Number.isFinite(x));
  if (valid.length < 2) return null;
  const min = Math.min(...valid), range = Math.max(...valid) - min;
  let points = "";
  values.forEach((v,i) => {
    if (v == null) return;
    const x = 300*i/(values.length-1), y = range ? 95-90*(v-min)/range : 50;
    points += (i && values[i-1] != null ? "L" : "M")+x+","+y;
  });
  return <svg className={s.spark} viewBox="0 0 300 100" preserveAspectRatio="none" role="img" aria-label={label} data-tone={valid[0] > valid[valid.length-1] ? "bad":"good"}>
    <defs><linearGradient id={id} x2="0" y2="1"><stop stopColor="currentColor" stopOpacity=".23"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></linearGradient></defs>
    {valid.length === values.length && <path d={points+"L300,100H0Z"} fill={"url(#"+id+")"}/>}
    <path d={points} fill="none" stroke="currentColor" strokeLinejoin="round" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
  </svg>;
}

function usePrices(ticker:string) {
  return useQuery({queryKey:["overview-prices",ticker,"1m"], queryFn:()=>api.stockPrices(encodeURIComponent(ticker),"1m"), staleTime:300000, refetchInterval:300000, retry:false}).data;
}

export function WatchPrice({ticker}:{ticker:string}) {
  const history=usePrices(ticker);
  if (!history?.points.length) return null;
  return <span className={s.price}>
    <span>{history.name}<small>{number(history.last_close,2)} {history.currency} · {shortDate(history.last_date)} {history.data_status!=="fresh" && "· prüfen"}</small></span>
    <span data-tone={!history.change_pct?"neutral":history.change_pct>0?"good":"bad"}>{signedPercent(history.change_pct,2)}<small>1 Monat</small></span>
    <Spark values={history.points.map(p=>p.close)} label={ticker+" · 1 Monat"}/>
  </span>;
}

function MarketCard({index}:{index:HomeDashboard["market"]["indices"][number]}) {
  const history=usePrices(index.ticker);
  const q=index.quote, change=q ? q.change_pct : index.change_pct;
  const available=index.phase_status==="available";
  return <Link className={s.index} href={"/market?ticker="+encodeURIComponent(index.ticker)}>
    <span className={s.name}><span>{index.label || index.ticker}{index.label && index.label !== index.ticker && <span className="ml-2 inline-block font-mono text-xs font-medium">{index.ticker}</span>}</span></span>
    <strong>{number(q?.price ?? index.close,2)}</strong>
    <span data-tone={!change?"neutral":change>0?"good":"bad"}>{signedPercent(change,2)}</span>
    <span className={s.phase} data-tone={available?marketTone(index.phase):"warning"}>● {available?index.phase_label?.replace(/^(ROT|GRÜN|GELB)\s*[-–]\s*/,""):"Ampelstand prüfen"}</span>
    {history?.data_status==="fresh" && <Spark values={history.points.map(p=>p.close)} label={index.label+" · 1 Monat"}/>}
    <small data-status={q?.status ?? index.status}>{indexQuoteLabel(q,index.as_of)}{(q?.status ?? index.status)==="stale" && " · veraltet"}{(q?.status ?? index.status)==="partial" && " · Vergleich fehlt"}
    {available && index.powertrend?.enabled && " · "+powerTrendPresentation(index.powertrend.state).label}</small>
  </Link>;
}

export function Overview({data}:{data:HomeDashboard}) {
  const snapshot=useQuery({queryKey:["portfolio-snapshot"],queryFn:api.portfolioSnapshot,refetchInterval:60000});
  const p=snapshot.data;
  const curve=useQuery({queryKey:["overview-curve",90],queryFn:()=>api.portfolioCurve({days:90}), staleTime:300000,refetchInterval:300000,enabled:!!p?.positions.length}).data;
  const missing=p && p.stop_coverage_total-p.stop_coverage_count;
  const count=data.review_positions_count;
  return <div className={s.board}>
    <section id="marktlage" aria-label="Marktlage" className={s.indices}>
      {data.market.indices.map(index=><MarketCard key={index.ticker} index={index}/>)}
    </section>
    {(!data.market.indices.length || data.market.status==="partial" || data.market.status==="missing") && <p data-tone="warning">{data.market.summary || "Marktdaten unvollständig"}</p>}
    <div className={s.pair}>
      <section id="mein-depot">
        <h2><Link href="/portfolio">Mein Depot</Link></h2>
        <strong>{p && p.data_quality_status!=="blocked" ? number(p.total_value,2)+" "+(p.currency || "") : snapshot.isLoading?"…":"Depotwert nicht verfügbar"}</strong>
        {p && (p.data_quality_status!=="trusted" || snapshot.isError) && <small data-tone="warning">Datenqualität prüfen</small>}
        {p && <DayChange data={p} />}
        {curve && curve.points.length>1 && <Link href="/portfolio/performance" className={s.curve}>
          <Spark values={curve.points.map(v=>v.valuation_complete===false?null:v.depot_value)} label="Depotwert im Zeitverlauf"/>
          <small>{curve.model==="current_holdings"?"Heutiger Bestand rückgerechnet":"Depotwert inkl. Geldflüssen"} · {shortDate(curve.points[0].date)} – {shortDate(curve.points[curve.points.length-1].date)}{curve.data_status!=="fresh" && " · eingeschränkt"}</small>
        </Link>}
      </section>
      <section className={s.actions}><h2>Handlungsbedarf</h2>
        <Link href="/portfolio#positionen" data-tone={missing?"bad":"neutral"}><ShieldAlert/>{missing==null || !p?.stop_coverage_total || snapshot.isError?"Stopp-Abdeckung prüfen":missing===0?"Alle Stopps gesetzt":missing===1?"1 Stopp fehlt":missing+" Stopps fehlen"}<ChevronRight/></Link>
        <Link href="/sell-monitor" data-tone={count?"warning":"neutral"}><Search/>{data.errors.includes("sell")?"Verkaufsmonitor prüfen":count===1?"1 Position prüfen":count+" Positionen prüfen"}<ChevronRight/></Link>
        <Link href="#termine"><CalendarDays/>Nächste Earnings<ChevronRight/></Link>
      </section>
    </div>
  </div>;
}
