"use client";
import { useQuery } from "@tanstack/react-query";
import { QueryState } from "@/components/ui/query-state";
import { LineChartCard } from "@/components/ui/line-chart-card";
import { useViewState } from "@/lib/view-state";
import { deskApi, money, percent } from "@/lib/desk";
import { portfolioYearStart } from "@/features/portfolio/portfolio-year";
import { curveGaps } from "@/features/portfolio/curve-gaps";
import { shortDepotDate } from "@/features/portfolio/depot-review";
import { FieldHelp } from "./field-help";
import helpStyles from "./field-help.module.css";
import { DeskLinks, Field, Metric, Panel, useDesk } from "./shared";

export function Performance() {
  const [view, setView] = useViewState("performance", {
    start: portfolioYearStart(),
    benchmark: "SPY",
    account: "main",
  });
  const desk = useDesk();
  const query = useQuery({
    queryKey: ["desk-performance", view.start, view.benchmark, view.account],
    queryFn: () =>
      deskApi.performance(view.start, view.benchmark, view.account),
    staleTime: 60_000,
  });
  const data = query.data;
  const valuationStart = data?.valuation_start === undefined ? data?.start : data.valuation_start;
  const valuationEnd = data?.valuation_end === undefined ? data?.end : data.valuation_end;
  const valuationPeriod = valuationStart && valuationEnd
    ? `${shortDepotDate(valuationStart)} bis ${shortDepotDate(valuationEnd)}`
    : null;
  const gaps = curveGaps(data?.points ?? []);
  const observedDrawdown = data?.observed_drawdown_pct != null;
  return (
    <div className="space-y-5">
      <DeskLinks />
      <Panel title="Depotperformance">
        <div className="flex flex-wrap gap-3">
          <Field label="Depot" help="Wählt das Depot aus, dessen Buchungen und Kurse ausgewertet werden.">
            <select
              className="input-dark"
              value={view.account}
              onChange={(e) => setView({ account: e.target.value })}
            >
              <option value="main">Bestehendes Depot</option>
              {desk.data?.accounts.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Ab Datum" help="Legt den Beginn der Auswertung fest. Standard ist der 1. Januar des laufenden Jahres.">
            <input
              type="date"
              className="input-dark"
              value={view.start}
              onChange={(e) => {
                if (e.target.value) setView({ start: e.target.value });
              }}
            />
          </Field>
          <Field label="Vergleichsmaßstab" help="Wählt den Index oder ETF, mit dem du das Depot für denselben Zeitraum vergleichst.">
            <select
              className="input-dark"
              value={view.benchmark}
              onChange={(e) => setView({ benchmark: e.target.value })}
            >
              {[
                ["SPY", "S&P 500 ETF"],
                ["QQQ", "Nasdaq 100 ETF"],
                ["IWM", "Russell 2000 ETF"],
                ["RSP", "S&P 500 gleichgewichtet"],
                ["^GSPC", "S&P 500 Index"],
              ].map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <QueryState
          loading={query.isLoading}
          error={query.error}
          hasData={Boolean(data)}
          onRetry={() => query.refetch()}
        />
        {data && (
          <>
            <div className={`${helpStyles.label} ${helpStyles.anchor}`}>
              <p className="text-sm text-[#526174]">
                {valuationPeriod ? <>Auswertung vom <strong>{valuationPeriod}</strong></> : "Kein bewertbarer Zeitraum"} · Basiswährung {data.currency} ·{" "}
                {data.covered_points} von {data.total_points} Tagen bewertbar
              </p>
              <FieldHelp label="Zeitraum, Basiswährung und Datenabdeckung" text="Der Zeitraum zeigt die verwendeten Bewertungsstichtage. Geldbeträge stehen in der Basiswährung. Die Abdeckung gibt an, für wie viele Tage eine Auswertung vorliegt." />
            </div>
            {valuationEnd && valuationEnd < data.end && <p role="status" className="app-notice">
              Letzter bewertbarer Depotstand am {shortDepotDate(valuationEnd)}. Bis zum {shortDepotDate(data.end)} fehlen neuere Bewertungen.
            </p>}
            {gaps.length > 0 && <details className="border-y border-[var(--border)] text-sm">
              <summary className="cursor-pointer py-2 font-semibold">Lücken der Depotkurve anzeigen</summary>
              <ul className="mb-3 list-disc space-y-1 pl-5">
                {gaps.map(gap => <li key={gap.from}>
                  {shortDepotDate(gap.from)}{gap.from !== gap.to && ` bis ${shortDepotDate(gap.to)}`} · {gap.count} {gap.count === 1 ? "Tag" : "Tage"}{gap.instruments.length > 0 && ` · ${gap.instruments.join(", ")}`}
                </li>)}
              </ul>
            </details>}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Metric
                label="Zeitgewichtete Rendite (TWR)"
                value={percent(data.twr_pct)}
                help="Rechnet den Einfluss von Ein- und Auszahlungen heraus. Die Rendite gilt für den angezeigten Zeitraum."
              />
              <Metric
                label="Persönliche Rendite (XIRR, jährlich)"
                value={percent(data.mwr_annual_pct)}
                help="Berücksichtigt Höhe und Zeitpunkt der Ein- und Auszahlungen. Die Rendite wird auf ein Jahr hochgerechnet und kann bei kurzen Zeiträumen stark ausschlagen."
              />
              <Metric
                label={observedDrawdown ? "Größter beobachteter Rückgang" : "Größter Rückgang (Drawdown)"}
                value={percent(data.max_drawdown_pct ?? data.observed_drawdown_pct)}
                help={observedDrawdown
                  ? "Größter Rückgang von einem Hoch zu einem späteren Tief in den vorhandenen Bewertungen. In den Kurslücken kann der Rückgang größer gewesen sein."
                  : "Größter prozentualer Rückgang von einem Hoch zu einem späteren Tief im ausgewerteten Zeitraum."}
              />
              <Metric
                label="Ergebnis nach externen Cashflows"
                value={money(data.period_result, data.currency)}
                help="Depotwert am Ende minus Depotwert am Anfang, bereinigt um Ein- und Auszahlungen. Erfasste Gebühren und Steuern fließen ein."
              />
              <Metric
                label="Einzahlungen minus Auszahlungen"
                value={money(data.external_flow, data.currency)}
                help="Saldo deiner externen Geldbewegungen. Ein positiver Wert bedeutet, dass mehr Geld eingezahlt als ausgezahlt wurde."
              />
              <Metric
                label={`${data.benchmark} · Kursrendite`}
                value={percent(data.benchmark_return_pct)}
                help="Kursänderung des gewählten Vergleichsmaßstabs über denselben Zeitraum, umgerechnet in die Depotwährung. Ausschüttungen bleiben bei der Kursrendite außen vor."
              />
            </div>
            <p className="text-sm">{data.note}</p>
            <p className="text-sm text-[#526174]">{data.benchmark_note}</p>
          </>
        )}
      </Panel>
      {data && (
        <LineChartCard
          title="Depot und gewählter Vergleich"
          caption={valuationPeriod ? `${valuationPeriod} · ${data.currency} · gemeinsamer Basiswert 100` : "Kein bewertbarer Zeitraum"}
          points={data.points.map(({ date, portfolio_index, benchmark_index }) => ({ date, portfolio_index, benchmark_index }))}
          series={[
            { key: "portfolio_index", label: "Depot", color: "#0f766e" },
            { key: "benchmark_index", label: data.benchmark, color: "#a855f7" },
          ]}
          isLoading={query.isLoading}
          error={query.error}
        />
      )}
    </div>
  );
}
