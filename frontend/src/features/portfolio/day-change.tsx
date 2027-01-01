import { ArrowDownRight, ArrowUpRight, ChevronDown } from "lucide-react";
import type { PortfolioSnapshot } from "@/lib/types/api";
import { shortDepotDate } from "./depot-review";
import styles from "./day-change.module.css";

const berlin = { timeZone: "Europe/Berlin" };
const dateKey = new Intl.DateTimeFormat("sv-SE", berlin);
const clock = new Intl.DateTimeFormat("de-DE", { ...berlin, hour: "2-digit", minute: "2-digit" });

function number(value: number) {
  return value.toLocaleString("de-DE", {
    minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
  });
}

function tone(value: number) {
  return value > 0 ? styles.positive : value < 0 ? styles.negative : "";
}

export function DayChange({ data, hidden = false }: { data: PortfolioSnapshot; hidden?: boolean }) {
  const { day, currency = "EUR" } = data;
  if (data.data_quality_status === "blocked") return null;
  if (!day) return data.positions.length ? <div className={styles.note}>Tagesvergleich derzeit nicht verfügbar</div> : null;

  const money = (value: number, signed = true) =>
    value.toLocaleString("de-DE", { style: "currency", currency, signDisplay: signed ? "exceptZero" : "auto" });
  const current = dateKey.format(new Date()) === day.date;
  const title = current ? "Heute" : shortDepotDate(day.date);
  const rows = Object.entries(day.contributions).sort((a,b) => Math.abs(b[1]) - Math.abs(a[1]));
  const max = Math.abs(rows[0]?.[1] ?? 0);
  const partial = day.amount == null;
  const value = day.amount ?? rows.reduce((sum, [,amount]) => sum + amount, 0);
  const fetched = day.fetched_at ? new Date(day.fetched_at) : null;
  const reference = day.previous_dates.length === 1
    ? "Seit Schluss am " + shortDepotDate(day.previous_dates[0])
    : day.previous_dates.length ? "Seit dem jeweiligen Vortagsschluss" : "Seit Kauf";
  const Arrow = value < 0 ? ArrowDownRight : ArrowUpRight;
  return <details className={styles.day}>
    <summary>
      <span className={styles.line}>
        <span className={styles.label}>{title}{partial && !rows.length && " · Vergleich ausstehend"}</span>
        {(!partial || rows.length > 0) && (!hidden || day.percent != null) &&
          <span className={tone(value)}>
            {value !== 0 && <Arrow size={19} aria-hidden="true" />}
            {partial && "Teilsumme "}
            {!hidden && money(value)}
            {day.percent != null && <span className={styles.percent}>{number(day.percent)} %</span>}
          </span>}
        {hidden && day.percent == null && "••••••"}
        <ChevronDown size={16} className={styles.chevron} aria-hidden="true" />
      </span>
      <span className={styles.note}>
        {partial ? "Vergleich fehlt für " + day.missing.join(", ") : reference}
        {day.provisional && " · vorläufig"}
        {fetched && <> · Abruf {dateKey.format(fetched) !== day.date && shortDepotDate(dateKey.format(fetched)) + " "}{clock.format(fetched)} Uhr</>}
      </span>
    </summary>
    <div className={styles.body}>
      {!hidden && day.previous_value != null && <div className={styles.row}>
        <span>Vergleichswert inkl. Cash</span><strong>{money(day.previous_value, false)}</strong>
      </div>}
      {!hidden && !!day.flows && <div className={styles.row}>
        <span>Externe Geldflüsse</span><strong>{money(day.flows)}</strong>
      </div>}
      {!hidden && rows.length > 0 && <div className={styles.list} aria-label="Beiträge zum Tagesergebnis">
        {rows.map(([ticker, amount]) => <div key={ticker} className={styles.entry}>
          <span>{ticker}</span>
          <span className={styles.track} aria-hidden="true">
            <span className={tone(amount)} style={{ width: max ? Math.abs(amount) / max * 100 + "%" : 0 }} />
          </span>
          <strong className={tone(amount)}>{money(amount)}</strong>
        </div>)}
      </div>}
      {day.carried.length > 0 && <div className={styles.note}>Noch kein neuer Handelstag für {day.carried.join(", ")}. Der letzte Schlusskurs gilt weiter.</div>}
      <div className={styles.note}>
        {partial && "Für den Gesamtvergleich fehlen Kurse oder Buchungsdaten. "}
        {day.percent == null && !partial && "Ohne positiven Vergleichswert entfällt die Prozentangabe. "}
        Käufe und Verkäufe sind berücksichtigt. Ein- und Auszahlungen zählen nicht zum Ergebnis.
        Beide Werte nutzen dieselben Wechselkurse. Kurse können verzögert sein.
      </div>
    </div>
  </details>;
}
