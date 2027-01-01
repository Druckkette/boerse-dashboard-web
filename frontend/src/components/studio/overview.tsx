"use client";
import { Badge } from "./badge";
import { useState, type ReactNode } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CalendarDays,
  ChevronRight,
  ClipboardCheck,
  Eye,
  EyeOff,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { api } from "@/lib/api/client";
import { DayChange } from "@/features/portfolio/day-change";
import { localizeKpiValue } from "@/lib/kpi-format";
import type { HomeDashboard, PortfolioSnapshot } from "@/lib/types/api";
import {
  useChartRange,
  curveSeries,
  date,
  money,
  num,
  percent,
  Plot,
} from "./chart";
import { TrendStrip } from "./trend-strip";
import { useStudioOptions } from "./shell";
import type { ModuleKey } from "./modules";
import { Positions } from "./positions";

export function Privacy() {
  const { prefs, toggle } = useStudioOptions();
  return (
    <button
      aria-pressed={prefs.hidden}
      onClick={() => toggle("hidden")}
      title={prefs.hidden ? "Depotbeträge anzeigen" : "Depotbeträge ausblenden"}
      aria-label="Depotbeträge ausblenden"
    >
      {prefs.hidden ? <EyeOff size={17} /> : <Eye size={17} />}
    </button>
  );
}
function Balance({ data }: { data: PortfolioSnapshot }) {
  const { prefs, open } = useStudioOptions();
  const [days, range] = useChartRange<number>(
    "depot-range",
    365,
    [30, 90, 180, 365, 1095, 1825],
  );
  const [compare, show] = useState(true);
  const [absolute, setAbsolute] = useState(false);
  const valueMode = absolute && !prefs.hidden;
  const active = data.positions.length > 0;
  const curve = useQuery({
    queryKey: ["overview-curve", days],
    queryFn: () => api.portfolioCurve({ days }),
    staleTime: 180000,
    refetchInterval: 300000,
    enabled: active,
  });
  const points = valueMode
      ? (curve.data?.points ?? []).map((p) => ({
          date: p.date,
          value: p.valuation_complete === false ? null : p.depot_value,
          comparison: null,
        }))
      : curveSeries(curve.data),
    last = points.at(-1);
  if (!active && data.total_value === 0)
    return (
      <div className="start">
        <div className="metric">Dein Depot</div>
        <h2>Wie möchtest du starten?</h2>
        <p>
          Importiere deine Buchungen oder trage die erste Position selbst ein.
          Danach siehst du hier deine Entwicklung im Vergleich zum S&amp;P 500.
        </p>
        <div className="row kpiRow">
          <Link className="primary" href="/portfolio/imports">
            Depot importieren <ArrowRight />
          </Link>
          <Link href="/portfolio#position-erfassen" className="secondary">
            Position erfassen
          </Link>
        </div>
        <button className="link" onClick={() => open("setup")}>
          Erste Schritte <ChevronRight />
        </button>
      </div>
    );
  return (
    <>
      <div className="metric">
        Depotwert <Privacy />
      </div>
      <div className="money">
        {prefs.hidden ? "••••••" : num(data.total_value)}
        <span>{data.currency === "EUR" ? "€" : data.currency}</span>
      </div>
      <DayChange data={data} hidden={prefs.hidden} />
      {active && !prefs.hidden && Number.isFinite(data.cash_balance) && (
        <div className="balanceFacts">
          <span>
            Positionen <b>{data.positions.length}</b>
          </span>
          <span>
            Barbestand{" "}
            <b className={data.cash_balance < 0 ? "warn" : ""}>
              {money(data.cash_balance, data.currency)}
            </b>
          </span>
          {Number.isFinite(data.invested_value) && (
            <span>
              Investiert <b>{money(data.invested_value, data.currency)}</b>
            </span>
          )}
        </div>
      )}
      {!active ? (
        <p className="status">Keine offenen Positionen.</p>
      ) : (
        <>
          {!prefs.hidden && (
            <div
              className="metricMode"
              role="group"
              aria-label="Darstellung des Depotverlaufs"
            >
              <button
                aria-pressed={!valueMode}
                onClick={() => setAbsolute(false)}
              >
                Rendite
              </button>
              <button
                aria-pressed={valueMode}
                onClick={() => setAbsolute(true)}
              >
                Depotwert
              </button>
            </div>
          )}
          <div className="controls">
            <div className="legend">
              <span>
                <i />
                {valueMode ? "Depotwert" : "Depot"}{" "}
                <b>
                  {valueMode
                    ? money(last?.value, curve.data?.currency || data.currency)
                    : percent(last?.value)}
                </b>
              </span>
              {last?.comparison != null && (
                <button
                  aria-pressed={compare}
                  onClick={() => show(!compare)}
                  title="Vergleich ein- oder ausblenden"
                >
                  <i className="bench" />
                  S&amp;P 500 <b>{percent(last.comparison)}</b>
                </button>
              )}
            </div>
            <div className="seg" role="group" aria-label="Zeitraum">
              {[
                [30, "1M"],
                [90, "3M"],
                [180, "6M"],
                [365, "1J"],
                [1095, "3J"],
                [1825, "5J"],
              ].map(([d, label]) => (
                <button
                  key={d}
                  aria-pressed={days === d}
                  className={days === d ? "chosen" : ""}
                  onClick={() => range(+d)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          {curve.isPending ? (
            <div className="loading" role="status">
              Verlauf wird geladen …
            </div>
          ) : curve.isError ? (
            <div role="alert" className="status">
              Verlauf nicht erreichbar.{" "}
              <button onClick={() => curve.refetch()}>Erneut versuchen</button>
            </div>
          ) : (
            <Plot
              key={days + "-" + valueMode}
              points={points}
              unit={valueMode ? curve.data?.currency || data.currency : "%"}
              label={
                valueMode
                  ? "Depotwert nach Datum"
                  : "Wertentwicklung im Vergleich"
              }
              compare={compare && last?.comparison != null}
            />
          )}
          <div className="between kpiRow">
            <div className="quiet">
              {curve.data && (
                <>
                  {curve.data.model === "current_holdings"
                    ? "Heutiger Bestand rückgerechnet"
                    : curve.data.model === "execution_history"
                      ? valueMode
                        ? "Depotwert inkl. Geldflüssen"
                        : "Aus Buchungen"
                      : "Depotverlauf"}
                  {points.length > 0 &&
                    " · " + date(points[0].date) + " – " + date(last?.date)}
                  {curve.data.data_status !== "fresh" && (
                    <details>
                      <summary>Datengrundlage prüfen</summary>
                      {curve.data.message || "Unvollständige Historie"}
                    </details>
                  )}
                </>
              )}
            </div>
            <Link className="link" href="/portfolio/performance">
              Performance <ChevronRight />
            </Link>
          </div>
        </>
      )}
      {data.data_quality_status !== "trusted" && (
        <Link className="quiet" href="/portfolio">
          Einzelne Risikokennzahlen prüfen →
        </Link>
      )}
    </>
  );
}
function Task({
  href,
  icon,
  title,
  sub,
  warn = false,
}: {
  href: string;
  icon: ReactNode;
  title: string;
  sub: ReactNode;
  warn?: boolean;
}) {
  return (
    <Link href={href} className="task">
      <span className={warn ? "flag" : "flag slate"}>{icon}</span>
      <span>
        <b>{title}</b>
        <span className="sub">{sub}</span>
      </span>
      <ChevronRight />
    </Link>
  );
}
export function StudioOverview({
  data,
  children,
  openStatus,
}: {
  data: HomeDashboard;
  children: ReactNode;
  openStatus: () => void;
}) {
  const { prefs, open, order } = useStudioOptions();
  const snapshot = useQuery({
    queryKey: ["portfolio-snapshot"],
    queryFn: api.portfolioSnapshot,
    staleTime: 30000,
    refetchInterval: 60000,
  });
  const p = snapshot.data,
    missing = p?.positions.filter((x) => x.stop_price == null) ?? [];
  const count = data.errors.includes("sell")
    ? null
    : data.review_positions_count;
  const alerts = data.portfolio_alerts ?? [];
  const review = [...new Set(alerts.map((a) => a.ticker).filter(Boolean))];
  const actions = alerts.filter((a) => a.category === "action").length;
  const dataOnly =
    review.length > 0 && alerts.every((a) => a.category === "data");
  const next = data.earnings?.rows
    .filter((v) => v.days_until >= 0 && v.scopes.includes("portfolio"))
    .sort((a, b) => a.days_until - b.days_until)[0];
  const phase = data.market.session?.phase;
  const session =
    phase === "open"
      ? "US-Handel geöffnet"
      : phase === "closed"
        ? "US-Handel geschlossen"
        : "Handelsstatus prüfen";
  const modules: Record<ModuleKey, ReactNode> = {
    markets: <TrendStrip market={data.market} />,
    balance: (
      <section id="mein-depot">
        {snapshot.isPending ? (
          <div className="loading" role="status">
            Depot wird geladen …
          </div>
        ) : !p || snapshot.isError ? (
          <div className="status" role="alert">
            Depot nicht verfügbar.{" "}
            <button onClick={() => snapshot.refetch()}>Erneut versuchen</button>
          </div>
        ) : p.data_quality_status === "blocked" ? (
          <div className="start">
            <h2>Depotwert unvollständig</h2>
            <p>Bitte prüfe Kurse und Einstand deiner Positionen.</p>
            <Link className="primary" href="/portfolio">
              Depot prüfen
            </Link>
          </div>
        ) : (
          <Balance data={p} />
        )}
      </section>
    ),
    focus: (
      <aside className="actionsPanel" aria-label="Heute im Blick">
        <div className="todo" id="handlungsbedarf">
          <div className="asideHead">
            <h2>Heute im Blick</h2>
          </div>
          <Task
            icon={<ClipboardCheck />}
            href="/sell-monitor"
            title={
              count === 0
                ? "Keine offenen Prüfungen"
                : count == null
                  ? "Verkaufsmonitor prüfen"
                  : dataOnly
                    ? count === 1
                      ? "Daten für 1 Position prüfen"
                      : "Daten für " + count + " Positionen prüfen"
                    : count +
                      (count === 1 ? " Position prüfen" : " Positionen prüfen")
            }
            warn={!!count}
            sub={
              count && review.length ? (
                <>
                  {actions > 0 && (
                    <span className="reviewAction">
                      {actions} {actions === 1 ? "Hinweis" : "Hinweise"} mit
                      Handlungsbedarf
                    </span>
                  )}
                  <span className="reviewTickers">
                    {review.slice(0, 5).map((ticker) => (
                      <span key={ticker} className="inline-flex items-center gap-1"><Badge ticker={ticker}/>{ticker}</span>
                    ))}
                    {review.length > 5 && <span>+{review.length - 5}</span>}
                  </span>
                </>
              ) : (
                "Verkaufsmonitor öffnen"
              )
            }
          />
          {missing.length > 0 ? (
            <Task
              icon={<ShieldAlert />}
              warn
              href="/portfolio?filter=missing-stop#positionen"
              title={
                missing.length +
                (missing.length === 1 ? " Position" : " Positionen") +
                " ohne Stopp"
              }
              sub={
                missing
                  .map((x) => x.ticker)
                  .slice(0, 4)
                  .join(", ") + (missing.length > 4 ? " und weitere" : "")
              }
            />
          ) : p?.positions.length && p.data_quality_status !== "blocked" ? (
            <Task
              icon={<ShieldCheck />}
              title={
                p.stop_coverage_total != null &&
                p.stop_coverage_count === p.stop_coverage_total &&
                p.stop_coverage_total > 0
                  ? "Alle Stopps gesetzt"
                  : "Stopp-Abdeckung prüfen"
              }
              href="/portfolio"
              sub={
                p.stop_coverage_count +
                " von " +
                p.stop_coverage_total +
                " Positionen"
              }
            />
          ) : (
            <Task
              icon={<ClipboardCheck />}
              href="/workspace"
              title="Watchlist öffnen"
              sub="Werte beobachten und Einstiege planen"
            />
          )}
          <Task
            icon={<CalendarDays />}
            href="/calendar"
            title={next ? "Quartalszahlen · " + next.ticker : "Zum Kalender"}
            sub={
              !data.earnings || data.earnings.status === "error"
                ? "Termine prüfen"
                : next
                  ? date(next.date)
                  : "Termine und Ereignisse"
            }
          />
        </div>
        <div className="focusLinks">
          {prefs.sections && !prefs.hidden && (
            <a className="link" href="#aufgaben">
              Aufgaben und Pläne <ChevronRight />
            </a>
          )}
          <Link className="link" href="/jobs#data-quality">
            Datenqualität prüfen <ChevronRight />
          </Link>
          <button className="link" onClick={openStatus}>
            Daten & Meldungen{" "}
            {data.errors.length > 0 && (
              <span className="warn">· {data.errors.length} prüfen</span>
            )}{" "}
            <ChevronRight />
          </button>
        </div>
      </aside>
    ),
    positions: p && !!p.positions.length ? <Positions data={p} home /> : null,
    sections: !prefs.hidden ? (
      <div className="studioExtra">{children}</div>
    ) : null,
  };
  const visible = order.filter((key) => prefs[key] && modules[key]);
  return (
    <>
      <div className="fin">
        <h1 className="sr-only">Übersicht</h1>
        <div className="context">
          <i className={"dot " + (phase === "open" ? "live" : "")} />
          <span className="sessionInfo">
            {session}
            {data.market.session?.last_completed_as_of && (
              <>
                {" "}
                ·{" "}
                {prefs.markets && (
                  <span className="closeHint">Letzter Schluss </span>
                )}
                {date(data.market.session.last_completed_as_of)}
              </>
            )}
          </span>
          {prefs.focus && count != null && count > 0 && (
            <a
              className="jumpReview"
              href="#handlungsbedarf"
              aria-label={count + " Positionen prüfen"}
            >
              {count} {count === 1 ? "Prüfpunkt" : "Prüfpunkte"}{" "}
              <ChevronRight size={14} />
            </a>
          )}
          <button
            className="link"
            style={{ marginLeft: "auto" }}
            aria-label="Übersicht anpassen"
            onClick={() => open("layout")}
          >
            <SlidersHorizontal />
            <span className="desktop">Anpassen</span>
          </button>
        </div>
      </div>
      <div className="homeModules">
        {visible.map((key) => (
          <div
            className={
              "homeModule home-" +
              key +
              (key === "sections" || key === "positions" ? "" : " fin")
            }
            data-module={key}
            key={key}
          >
            {modules[key]}
          </div>
        ))}
        {!visible.length && (
          <div className="fin start">
            <h2>
              {snapshot.isPending
                ? "Übersicht wird geladen …"
                : "Keine sichtbaren Inhalte"}
            </h2>
            <button
              type="button"
              className="link"
              onClick={() => open("layout")}
            >
              Bereiche auswählen <ChevronRight />
            </button>
          </div>
        )}
      </div>
    </>
  );
}
export function DepotTitle({ data }: { data?: PortfolioSnapshot }) {
  const { prefs, open } = useStudioOptions();
  const k = data?.kpis.find((k) => k.label === "Unrealisiert");
  return (
    <div className="fin">
      <div className="between kpiRow">
        <div className="row">
          <h1>Depot</h1>
          <Privacy />
        </div>
        <div className="row">
          <button
            className="secondary desktop"
            onClick={() => open("preferences")}
          >
            <SlidersHorizontal />
            Darstellung
          </button>
          <Link className="primary" href="/portfolio/imports">
            Importieren
          </Link>
        </div>
      </div>
      {data && (
        <div className="summary">
          <div>
            <span className="sub">Depotwert</span>
            <b>
              {prefs.hidden
                ? "••••••"
                : data.data_quality_status === "blocked"
                  ? "–"
                  : money(data.total_value, data.currency)}
            </b>
          </div>
          <div>
            <span className="sub">Offenes Ergebnis</span>
            <b
              className={
                k?.tone === "bad" ? "down" : k?.tone === "good" ? "up" : ""
              }
            >
              {prefs.hidden
                ? "••••••"
                : k && data.data_quality_status !== "blocked"
                  ? localizeKpiValue(k.value)
                  : "–"}
            </b>
          </div>
          <div>
            <span className="sub">Positionen mit Stopp</span>
            <b>
              {data.stop_coverage_count} von {data.stop_coverage_total}
            </b>
          </div>
        </div>
      )}
      {data && <DayChange data={data} hidden={prefs.hidden} />}
      {data && !prefs.hidden && data.data_quality_status !== "blocked" && (
        <p className="cashLine">
          Wertpapiere <b>{money(data.invested_value, data.currency)}</b>{" "}
          <span>·</span> Barbestand{" "}
          <b className={data.cash_balance < 0 ? "warn" : ""}>
            {money(data.cash_balance, data.currency)}
          </b>
        </p>
      )}
      {!prefs.hidden && (
        <div className="row kpiRow depotLinks">
          <Link href="#depotverwaltung">Buchungen & Verwaltung</Link>
          <Link href="#depotverlauf">Verlauf</Link>
          <Link href="#depotanalyse">Risiko</Link>
          <Link href="/portfolio/performance">Performance</Link>
          <Link href="/portfolio/accounts">Weitere Depots</Link>
        </div>
      )}
      {data?.data_quality_status === "blocked" && (
        <p className="warn">
          Einstand oder Kurse prüfen. Die Bewertung ist unvollständig.
        </p>
      )}
      {data?.data_quality_status === "limited" && (
        <p className="quiet">Für einzelne Werte fehlen Risikokennzahlen.</p>
      )}
    </div>
  );
}
