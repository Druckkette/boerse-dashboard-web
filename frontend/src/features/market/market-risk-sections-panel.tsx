"use client";
import { GlossaryLabel, GlossaryText } from "@/components/ui/explanation";


import { useId, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, RotateCw } from "lucide-react";
import { LineChartCard } from "@/components/ui/line-chart-card";
import { api } from "@/lib/api/client";
import type {
  MarketAmpelWarningCheck,
  Tone
} from "@/lib/types/api";
import { labelForStatus } from "./data-status";
import { confirmedMarketPoint, marketDate, marketNumber, marketPercent } from "./market-journal-presentation";
import styles from "./market-journal.module.css";
import { useMarketRefetchInterval } from "./query-timing";

const earlyChecks = [
  "Bärische Intraday-Umkehrungen", "Closing Range", "Volumen an Aufwärtstagen",
  "Überdehnt", "Erholungsquote", "Sektorrotation", "Keine Sektorrotation"
];

function unevaluated(label: string, detail: string): MarketAmpelWarningCheck {
  return { label, detail, passed: false, active_warning: false, tone: "neutral" };
}

export function MarketRiskSectionsPanel({ ticker = "^GSPC" }: { ticker?: string }) {
  const refetchInterval = useMarketRefetchInterval();
  const ampelQuery = useQuery({
    queryKey: ["market-ampel", ticker, 90],
    queryFn: () => api.marketAmpel(ticker, 90),
    staleTime: 60_000,
    refetchInterval
  });
  const diagnosticsQuery = useQuery({
    queryKey: ["market-risk-sections-diagnostics", ticker],
    queryFn: () => api.marketDiagnostics(ticker),
    staleTime: 60_000,
    refetchInterval
  });
  const data = ampelQuery.data;
  const diagnostics = diagnosticsQuery.data;
  const fetching = ampelQuery.isFetching || diagnosticsQuery.isFetching;
  if (!data || data.source === "missing") {
    return <div className={styles.journal}>
      <p className={styles.notices} role="status">{ampelQuery.isLoading ? "Marktsignale laden …" : "Frühwarnzeichen und Warnzeichen sind aktuell nicht verfügbar."}</p>
    </div>;
  }

  const early = data.warning_checks.filter(check => earlyChecks.some(prefix => check.label.startsWith(prefix)));
  const warnings = data.warning_checks.filter(check => !early.includes(check));
  if (!early.some(check => check.label.includes("Sektorrotation"))) {
    early.push(unevaluated("Defensive Sektorrotation", "Der Vergleich der Sektorgruppen ist aktuell nicht verfügbar."));
  }
  if (!warnings.some(check => check.label.startsWith("Intermarket"))) {
    warnings.push(unevaluated("Intermarket-Konvergenz", "Der Vergleich der Indizes ist aktuell nicht verfügbar."));
  }
  for (const average of ["21-EMA", "50-SMA", "200-SMA"]) {
    if (!warnings.some(check => check.label.includes(average))) {
      warnings.push(unevaluated(average, "Für die Trendprüfung fehlen Kurs- oder Durchschnittsdaten."));
    }
  }
  const confirmed = confirmedMarketPoint(data);
  const rotations = diagnostics?.sector_rotation ?? [];
  const indices = diagnostics?.intermarket ?? [];

  const moves = indices.flatMap(item => item.day_pct == null ? [] : [item.day_pct]);
  const dayDirection = moves.length < 2 ? "Ohne Bewertung"
    : moves.some(move => move > 0) && moves.some(move => move < 0) ? "Divergenz" : "Gleichlauf";
  const trendChecks = ([
    ["21-EMA", confirmed?.ema21, confirmed?.ema21_held, confirmed?.consec_low_above_21],
    ["50-SMA", confirmed?.sma50, confirmed?.sma50_held, confirmed?.consec_low_above_50],
    ["200-SMA", confirmed?.sma200, confirmed?.sma200_held, confirmed?.consec_low_above_200]
  ] as const).flatMap(([label, average, held, streak]) => {
    const close = confirmed?.close;
    const low = confirmed?.low;
    return [
      { label: `Schluss über ${label}`, passed: close != null && average != null ? close > average : null, detail: `${marketNumber(close)} / ${marketNumber(average)}` },
      { label: `Tagestief über ${label}`, passed: low != null && average != null ? low > average : null, detail: `${marketNumber(low)} / ${marketNumber(average)}` },
      { label: `${label} gehalten`, passed: close != null && average != null ? held : null, detail: "Bestätigter Schlusskurs über dem Durchschnitt" },
      { label: `Mindestens drei Tagestiefs über ${label}`, passed: average != null && streak != null ? streak >= 3 : null, detail: `${streak ?? "—"} Handelstage in Folge` }
    ];
  });

  const fulfilled = trendChecks.filter(check => check.passed === true).length;
  const trendPassed = fulfilled === trendChecks.length;
  const trendWarning: RiskCheck = {
    label: "Trendprüfung im Detail",
    detail: `${fulfilled}/${trendChecks.length} erfüllt`,
    passed: trendPassed,
    active_warning: !trendPassed,
    tone: trendPassed ? "good" : "warning",
    details: (
          <ul className={styles.signalList}>{trendChecks.map(check => <li key={check.label} data-tone={check.passed == null ? "neutral" : check.passed ? "good" : "warning"}>
            <div><h3><GlossaryLabel text={check.label} explanation={check.detail} /></h3><p>{check.detail}</p></div>
            <span>{check.passed == null ? "Ohne Bewertung" : check.passed ? "Erfüllt" : "Offen"}</span>
          </li>)}</ul>
    )
  };

  return <div className={styles.journal}>
    <header className={`${styles.toolbar} ${styles.signalToolbar}`}>
      <div className={styles.heading}><h2>Marktsignale</h2><span className={styles.mono}>{data.name} · {marketDate(data.confirmed_as_of || data.as_of)} · {labelForStatus(data.data_status)}</span></div>
      <button className={styles.signalRefresh} type="button" disabled={fetching} onClick={() => {
        void ampelQuery.refetch();
        void diagnosticsQuery.refetch();
      }}>
        <RotateCw size={14} aria-hidden="true" className={fetching ? "animate-spin" : undefined} />
        Signale aktualisieren
      </button>
    </header>
    {ampelQuery.isError && <p className={styles.notices} role="status">Aktualisierung fehlgeschlagen. Angezeigt wird der zuletzt geladene Stand.</p>}
    <div className={`${styles.content} ${styles.signalGrid}`}>
      <RiskGroup marker="01" title="Frühwarnzeichen" tone="warning" checks={early} description="Schwächere Schlusskurse, Umkehrungen, Überdehnung und defensive Rotation.">
        <details className={styles.rules}>
          <summary><span>Trendabstände & Sektorrotation</span><ChevronDown size={15} aria-hidden="true" /></summary>
          <dl className={styles.signalMetrics}>{data.distance_tiles.map(tile => <div key={tile.label} data-tone={tile.tone}>
            <dt><GlossaryLabel text={tile.label} /></dt><dd>{tile.value} · {tile.indicator}</dd>
          </div>)}</dl>
          <dl className={styles.signalMetrics}>{rotations.map(group => <div key={group.group}>
            <dt><GlossaryLabel text={group.label} /> · 10 Handelstage</dt><dd>{marketPercent(group.avg_return_10d_pct)}</dd>
          </div>)}</dl>
          {!rotations.length && <p className={styles.phaseNote}>Sektorvergleich derzeit nicht verfügbar.</p>}
        </details>
      </RiskGroup>
      <RiskGroup marker="02" title="Warnzeichen" tone="bad" checks={[...warnings, trendWarning]} description="Distribution, Stau-Tage, Trendbrüche und Unterschiede zwischen den Indizes.">
        <details className={styles.rules}>
          <summary><span>Gleitende Durchschnitte & Indexvergleich</span><ChevronDown size={15} aria-hidden="true" /></summary>
          <p className={styles.signalEmpty}><strong>Intermarket-Divergenz im Tagesvergleich</strong> · {dayDirection}</p>
          <dl className={styles.signalMetrics}>{indices.map(item => <div key={item.ticker}>
            <dt>{item.name}</dt>
            <dd className={styles.indexComparison}><SignedPercent value={item.day_pct} /> zum Vortag · <SignedPercent value={item.dist_to_20d_high_pct} /> zum 20-Tage-Hoch</dd>
          </div>)}</dl>
          {!indices.length && <p className={styles.phaseNote}>Indexvergleich derzeit nicht verfügbar.</p>}
        </details>
      </RiskGroup>
    </div>
    <div className={styles.content}>
      <footer className={styles.footer}><span>Die Signale ergänzen die Marktphase. Preis- und Strukturregeln bleiben maßgeblich.</span></footer>
    </div>
  </div>;
}

type RiskCheck = MarketAmpelWarningCheck & { details?: ReactNode };

function SignedPercent({ value }: { value?: number | null }) {
  const tone = value == null || value === 0 ? "neutral" : value > 0 ? "good" : "bad";
  return <span className={styles.signedPercent} data-tone={tone}>{marketPercent(value)}</span>;
}

function RiskGroup({ marker, title, description, tone, checks, children }: {
  marker: string;
  title: string;
  description: string;
  tone: "warning" | "bad";
  checks: RiskCheck[];
  children: ReactNode;
}) {
  const heading = useId();
  const active = checks.filter(check => check.active_warning)
    .sort((left, right) => Number(right.tone === "bad") - Number(left.tone === "bad"));
  const rest = checks.filter(check => !check.active_warning);
  const unevaluatedCount = rest.filter(check => check.tone === "neutral").length;
  return <section className={styles.signalGroup} aria-labelledby={heading} data-tone={tone}>
    <header className={styles.signalHeading}>
      <span className={styles.mono} aria-hidden="true">{marker}</span>
      <div><h2 id={heading}><GlossaryLabel text={title} /></h2><p>{description}</p></div>
      <strong className={styles.mono} aria-label={`${active.length} aktiv`}>{active.length}<small>aktiv</small></strong>
    </header>
    {active.length ? <RiskList checks={active} /> : <p className={styles.signalEmpty}>Derzeit kein aktives Signal.</p>}
    {rest.length > 0 && <details className={styles.rules}>
      <summary><span>Weitere Prüfungen · {rest.length}{unevaluatedCount > 0 ? ` · ${unevaluatedCount} ohne Bewertung` : ""}</span><ChevronDown size={15} aria-hidden="true" /></summary>
      <RiskList checks={rest} />
    </details>}
    {children}
  </section>;
}

function RiskList({ checks }: { checks: RiskCheck[] }) {
  return <ul className={styles.signalList}>{checks.map(check => <li key={check.code || check.label} data-tone={check.tone}>
    <div>{check.details ? <details className={styles.rules}>
      <summary><span><GlossaryLabel text={check.label} explanation={check.detail} /> · {check.detail}</span><ChevronDown size={15} aria-hidden="true" /></summary>
      {check.details}
    </details> : <><h3><GlossaryLabel text={check.label} explanation={check.detail} /></h3><p>{check.detail}</p></>}</div>
    <span><i className={styles.dot} aria-hidden="true" />{check.active_warning ? check.tone === "bad" ? "Kritisch" : "Aktiv" : check.tone === "neutral" ? "Ohne Bewertung" : check.details ? "Positiv" : "Unauffällig"}</span>
  </li>)}</ul>;
}

export function MarketSentimentPositioningPanel({ ticker = "^GSPC" }: { ticker?: string }) {
  const refetchInterval = useMarketRefetchInterval();
  const volatilityQuery = useQuery({
    queryKey: ["market-sentiment-volatility"],
    queryFn: api.marketVolatility,
    staleTime: 60_000,
    refetchInterval: refetchInterval
  });
  const overviewQuery = useQuery({
    queryKey: ["market-sentiment-overview", ticker],
    queryFn: () => api.marketOverview(ticker),
    staleTime: 60_000,
    refetchInterval: refetchInterval
  });
  const volatility = volatilityQuery.data;
  const marginDebt = overviewQuery.data?.kpis.find((item) => item.label === "Margin Debt");
  const chartPoints =
    volatility?.points.map((point) => ({
      date: point.date,
      vix_close: point.vix_close,
      vix_sma10: point.vix_sma10,
      vix_overextension: point.vix_sma10 == null ? null : point.vix_sma10 * 1.2,
      vxx_close: point.vxx_close,
      vxx_ema21: point.vxx_ema21
    })) ?? [];

  const regime = volatility?.regime ?? "Nicht berechnet";
  const regimeTone = volatility ? volatilityTone(regime) : "neutral";
  const statusCards = (volatility?.status_cards ?? []).filter(item =>
    item.title !== "VIX Regime" && (item.title.includes("VIX") || item.title.includes("VXX"))
  );

  const stressMarkers = (volatility?.points ?? []).flatMap((point, index, points) =>
    point.vol_regime === "Risk Off bestätigt" && points[index - 1]?.vol_regime !== point.vol_regime
      ? [{ key: `stress-${point.date}`, date: point.date, value: point.vix_close, color: "var(--mj-red)", label: "Beginn einer bestätigten Stressphase", code: "S", legendLabel: "Bestätigte Stressphase" }]
      : []
  );

  return <>
    <div className={styles.categoryMeta}>
      <div>
        <p className={styles.eyebrow}>Volatilitätsregime</p>
        <p className={styles.categoryValue} data-tone={regimeTone}>{regime}</p>
        <p className={styles.muted}>{volatility?.as_of ? `Stand ${marketDate(volatility.as_of)}` : volatilityQuery.isLoading ? "Volatilität lädt …" : "Volatilitätsdaten fehlen"}</p>
      </div>
      <button className={styles.signalRefresh} type="button" disabled={volatilityQuery.isFetching || overviewQuery.isFetching} onClick={() => {
        void volatilityQuery.refetch();
        void overviewQuery.refetch();
      }}><RotateCw size={14} aria-hidden="true" className={volatilityQuery.isFetching || overviewQuery.isFetching ? "animate-spin" : undefined} /> Indikatoren aktualisieren</button>
    </div>
    {volatilityQuery.isError && volatility && <p className={styles.signalEmpty} role="status">Der letzte geladene Volatilitätsstand wird angezeigt.</p>}
    <div className={styles.sentimentMetrics}>
      {statusCards.map(item => <SignalCard key={item.title} title={item.title} value={item.status} detail={item.detail} tone={item.tone} />)}
      <SignalCard title="Margin Debt" value={marginDebt?.value ?? "—"}
        detail={marginDebt?.detail ?? (overviewQuery.isLoading ? "Positionierungsdaten laden …" : "Kein Margin-Debt-Snapshot verfügbar.")}
        tone={marginDebt?.tone ?? "neutral"} />
    </div>
    <div className={styles.volatilityChart}>
      <LineChartCard
        className={styles.chart}
        caption="Oben VIX in Punkten · unten VXX und seine 21-EMA in US-Dollar"
        error={volatility ? undefined : volatilityQuery.error}
        isLoading={volatilityQuery.isLoading}
        points={chartPoints}
        hideChartTools
        markers={stressMarkers}
        series={[
          { key: "vix_close", label: "VIX", color: "var(--mj-red)", formatter: (value) => value.toFixed(1) },
          { key: "vix_sma10", label: "VIX 10-SMA", color: "var(--mj-brand)" },
          { key: "vix_overextension", label: "Überdehnungsschwelle (+20 %)", color: "var(--mj-amber)" },
        ]}
        subSeries={[
          { key: "vxx_close", label: "VXX", color: "var(--mj-ma21)" },
          { key: "vxx_ema21", label: "VXX 21-EMA", color: "var(--mj-ma200)" },
        ]}
        subTitle="VXX · eigene Skala"
        statusLabel={regime}
        statusTone={regimeTone}
        title="Volatilität und Stressbestätigung"
      />
      <div className={styles.volatilityGuide}>
        <strong>Was der Chart zeigt</strong>
        <p><GlossaryText text={"Der VIX zeigt die aus S&P-500-Optionen abgeleitete Schwankungserwartung für die nächsten 30 Tage. Über der goldenen Linie liegt er mehr als 20 % über seinem 10-Tage-Durchschnitt. Das ist ein Hinweis auf Überdehnung."} /></p>
        <p><GlossaryText text={"Ein VXX-Kurs über seiner steigenden 21-EMA bestätigt den Stress im Dashboard. Die Markierung "} /><strong>S</strong> <GlossaryText text={" zeigt den Beginn einer Phase, in der VIX-Stress und VXX-Bestätigung zusammenfallen."} /></p>
      </div>
    </div>
  </>;
}

function SignalCard({ detail, title, tone, value }: { detail: string; title: string; tone: Tone; value: string }) {
  return <div className={styles.categoryRow}>
    <div className={styles.categoryCopy}><h3><GlossaryLabel text={title} /></h3><small>{detail}</small></div>
    <strong className={styles.categoryReading} data-tone={tone}>{value}</strong>
  </div>;
}

function volatilityTone(regime: string): Tone {
  if (regime === "Risk Off bestätigt") return "bad";
  if (regime.includes("Stress") || regime.includes("Fragile") || regime.includes("Schock")) return "warning";
  if (regime.includes("Risk On")) return "good";
  return "neutral";
}
