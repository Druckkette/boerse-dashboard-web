"use client";
import {useQuery} from "@tanstack/react-query";
import {useState} from "react";
import {api} from "@/lib/api/client";

const labels: Record<string,string> = {
  short_price_history:"Kurze Historie",inactive_price_series:"Kursreihe prüfen",awaiting_snapshot:"Bericht fehlt",
  statements:"Finanzberichte", beta:"Beta", assessment:"Bewertung",
  fmp_plan_restricted:"FMP-Tarif", waiting_sec_data:"SEC-Veröffentlichung", unsupported_taxonomy:"Berichtsformat",
  provider_error:"Anbieterfehler", provider_rate_limited:"Abruflimit", older_report_data:"Älterer Bericht",
  waiting_yahoo_data:"Yahoo", waiting_source:"Datenquelle", unknown_data_gap:"Ursache offen", error:"Technischer Fehler",
};
function stamp(day:string|null) {
  return day ? new Date(day).toLocaleString("de-DE",{timeZone:"Europe/Berlin",day:"2-digit",month:"2-digit",year:"2-digit",hour:"2-digit",minute:"2-digit"}) : "Offen";
}
const missing = [["quarter","Nur Quartale"],["annual","Nur Jahre"],["both","Quartale und Jahre"],["missing","Kein Bericht"]];
const checks = [["period","Stichtage prüfen"],["target","Neuer Bericht offen"],["proof","Quellenbeleg offen"]];
const indicators = [["technical","Abrufproblem"],["listed","Unter 4 Jahren gelistet"],["outside","Universum verlassen"],["pause","Längere Wartezeit"]];
type Item = Awaited<ReturnType<typeof api.qualityOverview>>["items"][number];
function matches(item:Item, filter:string){
  if (!filter) return true;
  if (filter==="technical") return item.technical;
  if (filter==="listed") return !!item.listed;
  if (filter==="outside") return item.outside;
  if (filter==="pause") return !!item.pause;
  return item.coverage===filter;
}
const providers=[
  ["SEC","sec_responses","sec_ok","Erfolgreiche HTTP-Antworten"],
  ["FMP","fmp_responses","fmp_ok","Erfolgreiche HTTP-Antworten"],
  ["Alpha Vantage","alpha_measured","alpha_valid_count","Verwertbare Berichte"],
  ["Yahoo","yahoo_batches","yahoo_nonempty","Kursabfragen mit Ergebnissen"],
  ["Alpaca","alpaca_requests","alpaca_valid_count","Geprüfte Kursreihen"],
];
export function QualityPanel(){
  const {data,isLoading,isError,refetch,isFetching}=useQuery({queryKey:["private-source-quality"],queryFn:api.qualityOverview,staleTime:90000,refetchInterval:120000});
  const [query,search]=useState("");
  const [group,select]=useState("all");
  const [page,go]=useState(0);
  const [filter,choose]=useState("");
  const items=data?.items??[];
  const reports=items.filter(x=>x.group==="statements");
  const count=(keys:string[][])=>reports.filter(x=>keys.some(([key])=>matches(x,key))).length;
  const breakdown=(options:string[][])=><div className="mt-2 flex flex-wrap gap-2">{options.map(([key,title])=>
    <button key={key} type="button" aria-pressed={filter===key} className={button+" aria-pressed:border-teal-700 aria-pressed:bg-teal-50 aria-pressed:text-teal-900"}
      onClick={()=>{choose(filter===key?"":key);go(0)}}>{title} · {reports.filter(x=>matches(x,key)).length}</button>)}</div>;
  const result=items.filter(x=>matches(x,filter)&&(group==="all"||x.group===group||(group==="tracked"&&(x.held||x.watched))||(group==="identity"&&x.warning))&&
    [x.symbol,x.reason,x.detail,x.warning,labels[x.reason]??""].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const max=Math.max(0,Math.ceil(result.length/8)-1);
  const current=Math.min(page,max);
  const u=data?.usage??{};
  const button="min-h-9 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:border-teal-600 disabled:opacity-45";
  return <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 text-slate-800 sm:p-5" id="quellenpruefung">
    <div className="flex flex-wrap items-center justify-between gap-3"><div>
      <h2 className="text-lg font-semibold">Datenqualität &amp; Systemzustand</h2>
      <p className="text-xs text-slate-500">{data ? "Prüfstand "+stamp(data.at)+" Uhr · Berlin" : "Quellen und offene Prüfungen"}</p>
    </div><button className={button} disabled={isFetching} onClick={()=>void refetch()}>Neu laden</button></div>
    {isError&&<p role="alert">Quellendaten sind vorübergehend nicht verfügbar.</p>}
    {isLoading&&<p role="status">Prüfungen werden geladen …</p>}
    {data&&<>
      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">{providers.map(([name,total,success,hint])=>{
        const n=u[total]??0,ok=u[success]??0;
        const key=name==="FMP"?"fmp":name==="Alpha Vantage"?"alpha":"";
        const budget=key?data.sources.budgets[key]:0;
        const available=name==="Alpaca"?data.alpaca:name==="Alpha Vantage"?data.sources.alpha_configured:name==="FMP"?data.sources.fmp_configured:true;
        const pause=data.sources.pauses[name];
        return <div key={name} className="rounded-xl border border-slate-200 bg-slate-50 p-3">
          <div className="text-sm font-semibold">{name}</div>
          <div className="my-1 text-lg font-semibold tabular-nums">{n?Math.round(ok*100/n)+" %":"–"} <span className="text-xs font-normal text-slate-500">{n?ok+" von "+n:"Keine Messung"}</span></div>
          <div className="text-xs text-slate-600">{hint}</div>
          <div className="mt-2 text-xs font-medium text-teal-800">{!available?"Zugang fehlt":pause?"Pause bis "+stamp(pause):data.sources.unavailable?"Zähler nicht erreichbar":budget?Math.max(0,budget-(u[key+"_requests"]??0))+" von "+budget+" Abrufen übrig":"Kein lokales Tageslimit"}</div>
        </div>})}</div>
      <p className="text-xs text-slate-600">Messungen seit Tagesbeginn in UTC oder seit Aktivierung der Zähler. Eine erfolgreiche Antwort kann unvollständig sein. Tarifgrenzen gelten zusätzlich. {u.fmp_402_count??0} tarifbedingte FMP-Ablehnungen · {u.sec_403_count??0} SEC-Sperren.</p>
      {data.comparison?.checked&&<details className="rounded-lg border border-slate-200 px-3 py-2 text-sm"><summary className="cursor-pointer">US-Kursabgleich · {stamp(data.comparison.checked)} · {data.comparison.bars?.length??0} Vergleichskurse</summary>
        <p className="py-2 text-xs">Historische SIP-Kurse in USD ohne Splitbereinigung. Ein abweichender Kurs wird nicht automatisch übernommen.</p>
        {Object.entries(data.comparison.statuses??{}).map(([ticker,status])=><div key={ticker} className="border-t border-slate-100 py-1"><strong>{ticker}</strong> · {status==="ok"?"Vergleich verfügbar":status==="no_history"?"Keine Historie":status==="symbol"?"Symbol prüfen":status.replace("http_","HTTP ")}
          {data.comparison?.bars?.filter(b=>b.ticker===ticker).map(b=><div className="text-xs text-slate-600" key={b.date}>{b.date} · Depotdatenbank {b.previous??"–"} · SIP {b.close} · {b.close_matches?"identisch":"abweichend"}</div>)}
        </div>)}</details>}
      <div className="flex flex-wrap gap-2">{[["all","Alle"],["tracked","Depot & Watchlist"],["statements","Finanzberichte"],["beta","Beta"],["assessment","Bewertung"],["identity","Symbole prüfen"]].map(([key,title])=>
        <button key={key} type="button" aria-pressed={group===key} className={button+" aria-pressed:border-teal-700 aria-pressed:bg-teal-50 aria-pressed:text-teal-900"} onClick={()=>{select(key);choose("");go(0)}}>{title} · {items.filter(x=>key==="all"||x.group===key||(key==="tracked"&&(x.held||x.watched))||(key==="identity"&&x.warning)).length}</button>)}
        <input aria-label="Prüfungen filtern" value={query} onChange={e=>{search(e.target.value);go(0)}} placeholder="Symbol oder Ursache suchen" className="min-h-9 min-w-0 flex-1 rounded-lg border border-slate-300 px-3 text-sm"/></div>
      {group==="statements"&&reports.some(x=>x.coverage)&&<div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">Warum sind Finanzberichte offen?</h3>
          <button type="button" className={button} disabled={!filter&&!query} onClick={()=>{choose("");search("");go(0)}}>Filter zurücksetzen</button></div>
        <div className="grid gap-3 lg:grid-cols-2">
          <div><strong>{count(missing)} mit fehlenden Daten</strong>{breakdown(missing)}</div>
          <div><strong>{count(checks)} mit vollständigen Historien</strong>{breakdown(checks)}</div>
        </div>
        <div className="border-t border-slate-200 pt-2">Zusätzliche Hinweise · Überschneidungen möglich{breakdown(indicators)}</div>
        <p className="text-xs text-slate-600">Die Zahlen gelten für alle offenen Finanzberichte. Die Suche grenzt die Auswahl weiter ein. Der FMP-Tarif beschreibt den letzten Abruf und kann auch bei vollständigen Historien erscheinen. Ein junges Listing allein belegt keine fehlenden Vorjahre.</p>
      </div>}
      <div className="divide-y divide-slate-200 border-y border-slate-200">{result.slice(current*8,current*8+8).map(x=>
        <div key={x.symbol+x.group} className="grid gap-2 py-3 text-sm lg:grid-cols-[120px_minmax(0,1.3fr)_minmax(0,1fr)_190px]">
        <div><strong>{x.symbol}</strong> {x.held?"· Depot":x.watched?"· Liste":""}<div className="text-xs text-slate-500">{labels[x.group]??x.group}</div></div>
        <div>{x.detail}<div className="text-xs text-slate-500">{x.group==="statements"?"Letzter Abruf · ":""}{labels[x.reason]??x.reason}{x.listed?" · Gelistet seit "+x.listed:""}{x.outside?" · Universum verlassen":""}{x.pause?" · Längere Wartezeit":""}{x.last?" · Letzter Kurs "+x.last:""}{x.observations!==null?" · "+x.observations+" Kurstage":""}</div>{x.warning&&<div className="mt-1 text-xs text-amber-800">{x.warning}</div>}</div>
        <div className="text-slate-600">{x.effect}</div>
        <div className="text-xs leading-5 text-slate-600">Geprüft {stamp(x.checked)}<br/>Fällig {stamp(x.due)}</div></div>)}
        {!result.length&&<p className="py-4 text-sm">Keine offenen Prüfungen für diese Auswahl.</p>}</div>
      <div className="flex flex-wrap items-center gap-2 text-xs"><span className="mr-auto">{result.length} Prüfungen · Seite {current+1} von {max+1}</span><button className={button} disabled={!current} onClick={()=>go(current-1)}>Zurück</button><button className={button} disabled={current>=max} onClick={()=>go(current+1)}>Weiter</button></div>
    </>}
  </section>;
}
