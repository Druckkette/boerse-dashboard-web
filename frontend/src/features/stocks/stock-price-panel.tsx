"use client";
import { GlossaryText } from "@/components/ui/explanation";


import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { LineChartCard } from "@/components/ui/line-chart-card";
import type { ChartLevel, ChartMarker } from "@/components/ui/line-chart-card";
import { useProductUi } from "@/components/ui/ui-mode-provider";
import { useMarketRefetchInterval } from "@/features/market/query-timing";
import { api } from "@/lib/api/client";
import { formatNumber, formatPercent } from "@/lib/format";
import type { PriceBarPoint, PriceRange, SellRsChartPoint } from "@/lib/types/api";
import journal from "@/features/market/market-journal.module.css";
import styles from "./stock-journal.module.css";

const chartWindows = [63, 126, 0] as const;

export function StockPricePanel({
  ticker,
  range = "1y",
  title = "Kursverlauf",
  levels = [],
  markers = [],
  sellRsHistory,
  sellRsStrategy,
  analysisView = false
}: {
  ticker: string;
  range?: PriceRange;
  title?: string;
  levels?: ChartLevel[];
  markers?: ChartMarker[];
  sellRsHistory?: SellRsChartPoint[];
  sellRsStrategy?: string;
  analysisView?: boolean;
}) {
  const clean = ticker.toUpperCase();
  const journalView = useProductUi() && analysisView;
  const [windowSize, setWindowSize] = useState<number>(63);
  const usesSellRs = sellRsHistory !== undefined;
  const usesSellEma = usesSellRs && sellRsStrategy === "rs_line_ema";
  const refetchInterval = useMarketRefetchInterval();
  const query = useQuery({
    queryKey: ["stock-prices", clean, range],
    queryFn: () => api.stockPrices(clean, range),
    staleTime: 60_000,
    refetchInterval
  });
  const benchmarkQuery = useQuery({
    queryKey: ["stock-prices", "SPY", range],
    queryFn: () => api.stockPrices("SPY", range),
    staleTime: 60_000,
    enabled: clean !== "SPY" && !usesSellRs
  });
  const rsQuery = useQuery({
    queryKey: ["stock-rs", clean],
    queryFn: () => api.stockRs(clean),
    staleTime: 60_000,
    enabled: clean !== "SPY" && !usesSellRs
  });
  const history = query.data;
  const rsHistory = useMemo(() => sellRsHistory ?? rsQuery.data?.item?.rs_history ?? [], [sellRsHistory, rsQuery.data?.item?.rs_history]);
  const chartPoints = useMemo(
    () => buildTechnicalOverlayPoints(history?.points ?? [], benchmarkQuery.data?.points ?? [], rsHistory, usesSellRs),
    [benchmarkQuery.data?.points, history?.points, rsHistory, usesSellRs]
  );
  const autoMarkers = useMemo(() => buildAutoMarkers(chartPoints), [chartPoints]);
  const hasRelativeLine = clean !== "SPY" && chartPoints.some(point => point.rs != null);
  const hasRsHistory = hasRelativeLine && rsHistory.length > 0;
  const hasBenchmark = hasRelativeLine && !usesSellRs && !hasRsHistory;

  const chart = (
    <LineChartCard
      key={journalView ? `${clean}:${windowSize}` : clean}
      className={journalView ? styles.chart : undefined}
      candleColors={journalView ? { up: "var(--journal-up)", down: "var(--journal-down)" } : undefined}
      hideChartTools={analysisView}
      initialVisiblePoints={journalView && windowSize ? windowSize : undefined}
      dateTickMode={journalView ? "weekly" : "ends"}
      caption={
        history?.points.length
          ? `Datenbasis ${history.points.length} Handelstage · Stand ${history.last_date ?? history.points.at(-1)?.date ?? history.as_of}${history.data_status === "stale" ? " (veraltet)" : history.data_status === "partial" ? " (unvollständig)" : ""}${journalView ? "" : `, ${formatPct(history.change_pct)} im Zeitraum`}${
              hasRsHistory ? ", RS-Linie aktiv" : hasBenchmark ? ", RS vs SPY aktiv" : ""
            }`
          : history ? "Keine gültigen Kursdaten verfügbar" : "Historische OHLC-Daten aus dem Backend"
      }
      error={query.error}
      isLoading={query.isLoading}
      points={chartPoints}
      chartMode="candlestick"
      series={[
        {
          key: "ema21",
          label: "21-EMA",
          color: journalView ? "var(--journal-blue)" : "#38bdf8",
          formatter: (value) => `${formatNumber(value, 2)} ${history?.currency ?? "USD"}`
        },
        {
          key: "sma50",
          label: "50-SMA",
          color: journalView ? "var(--journal-alert)" : "#fbbf24",
          formatter: (value) => `${formatNumber(value, 2)} ${history?.currency ?? "USD"}`
        },
        {
          key: "sma200",
          label: "200-SMA",
          color: journalView ? "var(--journal-violet)" : "#c084fc",
          formatter: (value) => `${formatNumber(value, 2)} ${history?.currency ?? "USD"}`
        }
      ]}
      levels={levels}
      markers={[...markers, ...autoMarkers]}
      subSeries={
        hasRsHistory
          ? [
              {
                key: "rs",
                label: "RS vs SPY",
                color: journalView ? "var(--journal-violet)" : "#f472b6",
                formatter: (value) => value.toFixed(usesSellRs ? 4 : 2)
              },
              {
                key: usesSellRs && !usesSellEma ? "rsSma21" : "rsEma21",
                label: usesSellRs && !usesSellEma ? "RS 21-SMA" : "RS 21-EMA",
                color: journalView ? "var(--journal-blue)" : "#38bdf8",
                formatter: (value) => value.toFixed(usesSellRs ? 4 : 2)
              },
              ...(usesSellEma ? [{ key: "rsEma34", label: "RS 34-EMA", color: "#fb923c", formatter: (value: number) => value.toFixed(4) }] : []),
              {
                key: usesSellRs && !usesSellEma ? "rsSma50" : "rsEma50",
                label: usesSellRs && !usesSellEma ? "RS 50-SMA" : "RS 50-EMA",
                color: journalView ? "var(--journal-alert)" : "#fbbf24",
                formatter: (value) => value.toFixed(usesSellRs ? 4 : 2)
              }
            ]
          : hasBenchmark
            ? [
                {
                  key: "rs",
                  label: "RS vs SPY",
                  color: journalView ? "var(--journal-violet)" : "#f472b6",
                  formatter: (value) => value.toFixed(1)
                }
              ]
            : []
      }
      subTitle={
        hasRsHistory
          ? usesSellEma ? "RS-Linie EMA · WRO #73: bestätigte Tagesschlüsse vs SPY mit 21-, 34- und 50-EMA" : usesSellRs ? "RS-Verkaufsregeln: bestätigte Tagesschlüsse vs SPY mit 21-SMA und 50-SMA" : "Relative Stärke vs SPY mit eigenem 21-EMA und 50-EMA"
          : hasBenchmark
            ? "Relative Stärke vs SPY, Start = 100"
            : ""
      }
      volumeKey="volume"
      volumeSeries={[
        {
          key: "volumeSma21",
          label: "Volumen SMA 21",
          color: "#64748b",
          formatter: formatVolume
        }
      ]}
      title={`${clean} ${title}`}
    />
  );
  if (!journalView) return chart;
  return <div className={`${journal.journal} ${styles.chartPanel}`}>
    <div className={styles.chartOptions} role="group" aria-label="Chartzeitraum">
      <span className={journal.eyebrow}>Chartzeitraum</span>
      {chartWindows.map(size => <button key={size} type="button" aria-pressed={windowSize === size} onClick={() => setWindowSize(size)}>{size ? `${size} Handelstage` : "1 Jahr"}</button>)}
    </div>
    {chart}
    <p className={`${journal.muted} ${styles.chartNote}`}><GlossaryText text={"Kerzen zeigen Eröffnung, Hoch, Tief und Schluss. Der Volumenbereich zeigt die gehandelte Stückzahl. Eine steigende RS-Linie zeigt relative Stärke gegenüber SPY."} /></p>
  </div>;
}

function buildTechnicalOverlayPoints(
  points: PriceBarPoint[],
  benchmarkPoints: PriceBarPoint[],
  rsHistory: Array<{ date: string; rs: number; rs_ema21?: number | null; rs_ema34?: number | null; rs_ema50?: number | null; rs_ma21?: number | null; rs_ma50?: number | null }>,
  usesSellRs: boolean
) {
  const closes = points.map((point) => point.close);
  const volumes = points.map((point) => point.volume);
  const ema21 = ema(closes, 21);
  const rsVsSpy = usesSellRs || rsHistory.length > 0 ? [] : buildRelativeStrength(points, benchmarkPoints);
  const rsByDate = new Map(rsHistory.map((point) => [point.date, point]));
  return points.map((point, index) => {
    const rsPoint = rsByDate.get(point.date);
    return {
      ...point,
      ema21: ema21[index],
      sma50: sma(closes, index, 50),
      sma200: sma(closes, index, 200),
      volumeSma21: nullableSma(volumes, index, 21),
      rs: rsPoint?.rs ?? rsVsSpy[index] ?? null,
      rsEma21: rsPoint?.rs_ema21 ?? null,
      rsEma34: rsPoint?.rs_ema34 ?? null,
      rsEma50: rsPoint?.rs_ema50 ?? null,
      rsSma21: rsPoint?.rs_ma21 ?? null,
      rsSma50: rsPoint?.rs_ma50 ?? null
    };
  });
}

function buildRelativeStrength(points: PriceBarPoint[], benchmarkPoints: PriceBarPoint[]) {
  const benchmarkByDate = new Map(benchmarkPoints.map((point) => [point.date, point.close]));
  const ratios = points.map((point) => {
    const benchmarkClose = benchmarkByDate.get(point.date);
    if (!benchmarkClose || benchmarkClose <= 0) return null;
    return point.close / benchmarkClose;
  });
  const first = ratios.find((value): value is number => typeof value === "number" && Number.isFinite(value));
  if (!first) return ratios.map(() => null);
  return ratios.map((value) => (typeof value === "number" && Number.isFinite(value) ? (value / first) * 100 : null));
}

function buildAutoMarkers(
  points: Array<PriceBarPoint & { ema21?: number | null; sma50?: number | null; sma200?: number | null }>
): ChartMarker[] {
  if (points.length < 20) return [];
  const markers: ChartMarker[] = [];
  const recent = points.slice(-252);
  const highPoint = recent.reduce((best, point) => ((point.high ?? point.close) > (best.high ?? best.close) ? point : best), recent[0]);
  markers.push({
    key: "auto-52w-high",
    date: highPoint.date,
    label: "52W High",
    value: highPoint.high ?? highPoint.close,
    color: "#38bdf8",
    code: "H",
    legendLabel: "52-Wochen-Hoch"
  });

  const latest = points.at(-1);
  if (latest?.ema21 && latest.close < latest.ema21) {
    markers.push({
      key: "auto-ema21-lost",
      date: latest.date,
      label: "<21EMA",
      value: latest.close,
      color: "#fbbf24",
      code: "E21",
      legendLabel: "unter EMA 21"
    });
  }
  if (latest?.sma50 && latest.close < latest.sma50) {
    markers.push({
      key: "auto-sma50-lost",
      date: latest.date,
      label: "<50SMA",
      value: latest.close,
      color: "#fb7185",
      code: "S50",
      legendLabel: "unter SMA 50"
    });
  }

  const volumeWindow = points.slice(-90).filter((point) => typeof point.volume === "number");
  const volumePoint = volumeWindow.reduce((best, point) => ((point.volume ?? 0) > (best.volume ?? 0) ? point : best), volumeWindow[0]);
  if (volumePoint && volumePoint.volume && volumePoint.volume > 0) {
    markers.push({
      key: "auto-volume-spike",
      date: volumePoint.date,
      label: "Vol Spike",
      value: volumePoint.close,
      color: "#a78bfa",
      code: "V",
      legendLabel: "Volumenspitze"
    });
  }

  return markers;
}

function sma(values: number[], index: number, period: number) {
  if (index + 1 < period) return null;
  const window = values.slice(index + 1 - period, index + 1);
  return window.reduce((sum, value) => sum + value, 0) / period;
}

function nullableSma(values: Array<number | null | undefined>, index: number, period: number) {
  if (index + 1 < period) return null;
  const window = values.slice(index + 1 - period, index + 1);
  if (window.some((value) => typeof value !== "number" || !Number.isFinite(value))) return null;
  return window.reduce<number>((sum, value) => sum + (value ?? 0), 0) / period;
}

function ema(values: number[], period: number) {
  const alpha = 2 / (period + 1);
  let previous: number | null = null;
  return values.map((value) => {
    previous = previous === null ? value : value * alpha + previous * (1 - alpha);
    return previous;
  });
}

function formatPct(value?: number | null) {
  return formatPercent(value, 1);
}

function formatVolume(value: number) {
  if (Math.abs(value) >= 1_000_000) return `${formatNumber(value / 1_000_000, 1)} Mio.`;
  if (Math.abs(value) >= 1_000) return `${formatNumber(value / 1_000, 1)} Tsd.`;
  return formatNumber(value, 0);
}
