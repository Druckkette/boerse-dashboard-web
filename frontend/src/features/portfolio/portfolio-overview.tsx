"use client";

import { useId, useState, type ReactNode } from "react";
import Link from "next/link";
import { CalendarDays, ChevronDown, ShieldCheck, TrendingUpDown } from "lucide-react";
import { earningsTime } from "@/features/home/home-sections";
import type { CalendarEvent } from "@/lib/desk";
import type { PortfolioSnapshot } from "@/lib/types/api";
import { earningsWindow, portfolioMovers, portfolioStopRisk, shortDepotDate } from "./depot-review";
import styles from "./portfolio-overview.module.css";

type View = "risk" | "movers" | "earnings";
type Props = {
  data: PortfolioSnapshot;
  hidden: boolean;
  events: CalendarEvent[];
  today: string;
  loading: boolean;
  failed: boolean;
  note?: string;
  retry: () => void;
};

function percent(value: number, signed = false) {
  return value.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2,
    signDisplay: signed ? "exceptZero" : "auto" }) + " %";
}

function move([ticker, pct]: [string, number]) {
  return <span className={pct > 0 ? styles.gain : styles.loss}>{ticker} {percent(pct, true)}</span>;
}

export function PortfolioOverview({ data, hidden, events, today, loading, failed, note, retry }: Props) {
  const [view, setView] = useState<View | null>(null);
  const id = useId();
  if (!data.positions.length) return null;
  const risk = portfolioStopRisk(data);
  const movers = portfolioMovers(data);
  const first = events[0];
  const money = (value: number, signed = false) => value.toLocaleString("de-DE", {
    style: "currency", currency: data.currency ?? "EUR", signDisplay: signed ? "exceptZero" : "auto",
  });
  const panels = [
    { key: "risk", label: "Stopprisiko", Icon: ShieldCheck, summary: risk.amount == null
      ? "Nicht berechenbar"
      : <>{!risk.complete && <span className={styles.warn}>Teilwert</span>}
        {risk.percent != null && <span>{percent(risk.percent)}</span>}
        {!hidden && <span className={risk.percent != null ? styles.wide : undefined}>{money(risk.amount)}</span>}
        {hidden && risk.percent == null && "••••••"}</> },
    { key: "movers", label: "Tagesbewegung", Icon: TrendingUpDown,
      summary: movers.gainers.length || movers.losers.length ? <>
        {movers.gainers.length > 0 && move(movers.gainers[0])}
        {movers.losers.length > 0 && move(movers.losers[0])}
      </> : movers.compared ? "Unverändert" : "Kein Vergleich" },
    { key: "earnings", label: "Quartalszahlen", Icon: CalendarDays,
      summary: failed ? "Abruf fehlgeschlagen" : loading ? "Lädt …" : first
        ? <>{first.ticker} {first.date === today ? "heute" : shortDepotDate(first.date).slice(0, 6)}
          {first.date_conflict && <span className={styles.warn}>unsicher</span>}
          {events.length > 1 && <span className={styles.count}>+{events.length - 1}</span>}</>
        : note ? "Daten fehlen" : "Keine in 35 Tagen" },
  ] as const;

  function ranking(title: string, rows: [string, number][]) {
    return <div>
      <h3>{title}</h3>
      {!rows.length && <div className={styles.note}>Keine</div>}
      {rows.map(row => {
        const [ticker] = row;
        const contribution = data.day?.contributions[ticker];
        return <Link key={ticker} className={styles.row} href={"/stocks/" + encodeURIComponent(ticker)}>
          {move(row)}
          {!hidden && Number.isFinite(contribution) && <span>{money(contribution!, true)}</span>}
        </Link>;
      })}
    </div>;
  }

  function tickers(title: string, names: string[]): ReactNode {
    if (!names.length) return null;
    return <div className={styles.flags}><strong>{title}</strong>
      {[...new Set(names)].map(ticker => <Link key={ticker} href={"/sell-monitor/" + encodeURIComponent(ticker)}>{ticker}</Link>)}
    </div>;
  }

  return <section className={styles.overview} aria-label="Depot im Blick">
    <div className={styles.switches}>
      {panels.map(({key, label, Icon, summary}) => <button key={key} type="button" aria-expanded={view === key}
        aria-controls={id} onClick={() => setView(view === key ? null : key)}>
        <span className={styles.title}><Icon size={16} aria-hidden="true" />{label}</span>
        <span className={styles.preview}>{summary}</span>
        <ChevronDown className={styles.arrow} size={15} aria-hidden="true" />
      </button>)}
    </div>
    <div id={id} className={styles.detail} hidden={!view}>
      {view === "risk" && <>
        <h3>{risk.complete ? "Modelliertes Stopprisiko" : "Stopprisiko der bewertbaren Positionen"}</h3>
        <div className={styles.total}>
          {risk.amount == null ? "Kein verlässlicher Wert" : <>
            {!hidden && <strong>{money(risk.amount)}</strong>}
            {risk.percent != null && <span>{percent(risk.percent)} des Depots inkl. Cash</span>}
          </>}
          <span>{risk.covered} von {data.positions.length} Positionen</span>
        </div>
        {tickers("Stopp erreicht oder unterschritten", risk.reached)}
        {tickers("Ohne Stopp", risk.missing)}
        {tickers("Bewertung fehlt", risk.unpriced)}
        {risk.amount != null && !hidden && risk.leaders.length > 0 && <div className={styles.risks}>
          <h3>Größte Risikobeiträge</h3>
          {risk.leaders.slice(0, 3).map(([ticker, amount]) =>
            <Link key={ticker} className={styles.row} href={"/sell-monitor/" + encodeURIComponent(ticker)}>
              <span>{ticker}</span><b>{money(amount)}</b>
            </Link>)}
        </div>}
        <p className={styles.note}>Das Modell summiert den möglichen Rückgang vom aktuellen Kurs bis zum jeweiligen Stopp.
          Bereits erreichte Stopps tragen mit null bei. Kurslücken können zu höheren Verlusten führen.</p>
      </>}
      {view === "movers" && <>
        <div className={styles.note}>
          {data.day && <>Handelstag {shortDepotDate(data.day.date)}{data.day.provisional && " · vorläufig"} · </>}
          {movers.compared} von {movers.total} Titeln vergleichbar
        </div>
        {movers.compared > 0 ? <>
          <div className={styles.rankings}>
            {ranking("Tagesgewinner", movers.gainers)}
            {ranking("Tagesverlierer", movers.losers)}
          </div>
          <p className={styles.note}>Jeweils bis zu drei offene Titel nach Kursänderung seit dem vorherigen Schluss.
            {!hidden && " Der Geldbetrag zeigt den Beitrag zum Tagesergebnis einschließlich heutiger Käufe und Verkäufe."}</p>
        </> : <p className={styles.note}>Für die Rangliste fehlen vergleichbare Kurse.</p>}
      </>}
      {view === "earnings" && <>
        <div className={styles.heading}>
          <h3>Quartalszahlen · nächste {earningsWindow} Tage</h3>
          <Link href="/calendar">Zum Kalender</Link>
        </div>
        {failed ? <div role="alert">Quartalstermine konnten nicht geladen werden. <button onClick={retry}>Erneut versuchen</button></div>
          : loading ? <span role="status">Termine werden geladen …</span> : <>
            {note && <p className={styles.warn}>{note}</p>}
            {!first && !note && <p className={styles.note}>Für deine offenen Positionen sind in diesem Zeitraum keine Termine hinterlegt.</p>}
            {events.map(event => <Link key={event.ticker} className={styles.row} href={"/stocks/" + encodeURIComponent(event.ticker)}>
              <b>{event.ticker}</b>
              <span><time dateTime={event.date}>{event.date === today ? "Heute" : shortDepotDate(event.date)}</time>
                {event.date_conflict && <small className={styles.warn}>Abweichende Termine</small>}</span>
              <span className={styles.time}>{earningsTime(event.time ?? "")}</span>
            </Link>)}
          </>}
      </>}
    </div>
  </section>;
}
