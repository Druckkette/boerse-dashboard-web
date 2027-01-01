import { useId, useState } from "react";
import type { PortfolioCurve } from "@/lib/types/api";
import { number, shortDate } from "./home-ui";
import s from "./overview.module.css";

type Values = (number | null)[];

function plot(values: Values) {
  const valid = values.filter((x): x is number => x !== null && Number.isFinite(x));
  if (valid.length < 2) return null;
  const min = Math.min(...valid);
  const max = Math.max(...valid);
  const series = values.map((value, i) => value === null || !Number.isFinite(value) ? null : {
    x: 100 * i / (values.length - 1),
    y: max === min ? 50 : 95 - 90 * (value - min) / (max - min),
    value,
  });
  const path = series.map((p, i) => p ? (series[i - 1] ? "L" : "M") + p.x + "," + p.y : "").join("");
  return { series, min, max, path, complete: valid.length === values.length, delta: valid.at(-1)! - valid[0] };
}

function Line({ graph }: { graph: NonNullable<ReturnType<typeof plot>> }) {
  const id = useId();
  return <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
    <defs><linearGradient id={id} x2="0" y2="1">
      <stop stopColor="currentColor" stopOpacity=".22"/><stop offset="1" stopColor="currentColor" stopOpacity=".01"/>
    </linearGradient></defs>
    {graph.complete && <path d={graph.path + "L100,100H0Z"} fill={"url(#"+id+")"}/>}
    <path d={graph.path} fill="none" stroke="currentColor" strokeLinejoin="round" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
  </svg>;
}

export function Spark({ values, label }: { values: Values; label: string }) {
  const graph = plot(values);
  return graph && <span className={s.spark} role="img" aria-label={label}
    data-tone={graph.delta < 0 ? "bad" : graph.delta > 0 ? "good" : "neutral"}>
    <Line graph={graph}/>
  </span>;
}

export function ValueChart({ curve, currency }: { curve: PortfolioCurve; currency?: string }) {
  const [cursor, setCursor] = useState<number | null>(null);
  const { points } = curve;
  const graph = plot(points.map(p => p.valuation_complete === false ? null : p.depot_value));
  if (!graph) return <p className={s.unavailable}>Für diesen Zeitraum fehlen vergleichbare Depotwerte.</p>;
  const last = points.length - 1;
  const index = Math.min(cursor ?? last, last);
  const value = graph.series[index];
  const label = points[index].date.split("-").reverse().join(".") + " · " + (value ? number(value.value, 2) + " " + (curve.currency || currency || "") : "Wert fehlt");
  const x = 100 * index / last;
  const precision = graph.max - graph.min < 5 ? 2 : 0;
  function showPoint(event: React.PointerEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    setCursor(Math.max(0, Math.min(last, Math.round((event.clientX - rect.left) * last / rect.width))));
  }
  const ticks = Array.from({ length: Math.min(5, points.length) }, (_, i) => Math.round(i * last / Math.min(4, last)));
  return <>
    <div className={s.chart}>
    <div className={s.scale} aria-hidden="true">
      {graph.min !== graph.max ? <>
        <span>{number(graph.max, precision)}</span>
        <span>{number((graph.max + graph.min) / 2, precision)}</span>
        <span>{number(graph.min, precision)}</span>
      </> : <span>{number(graph.min, 2)}</span>}
    </div>
    <div className={s.plot} role="slider" aria-label="Depotwert nach Datum" tabIndex={0}
      aria-valuemin={0} aria-valuemax={last} aria-valuenow={index} aria-valuetext={label}
      onFocus={() => setCursor(c => c ?? last)} onBlur={() => setCursor(null)}
      onKeyDown={event => {
        const to = { ArrowLeft: index - 1, ArrowRight: index + 1, ArrowUp: index + 1, ArrowDown: index - 1, Home: 0, End: last }[event.key];
        if (event.key === "Escape") setCursor(null);
        if (to == null) return;
        event.preventDefault();
        setCursor(Math.max(0, Math.min(last, to)));
      }}
      onPointerMove={showPoint} onPointerDown={showPoint}
      onPointerLeave={event => { if (event.pointerType === "mouse") setCursor(null); }}>
      <Line graph={graph}/>
      {value && <span className={s.dot} style={{ left: x + "%", top: value.y + "%" }}/>}
      {cursor != null && <>
        <span className={s.guide} style={{ left: x + "%" }}/>
        <span className={s.tooltip} style={{ left: x + "%", transform: "translateX(-" + x + "%)" }}>{label}</span>
      </>}
    </div>
    <div className={s.ticks}>{ticks.map(i => <span key={i}>{shortDate(points[i].date)}</span>)}</div>
    </div>
    <div className={s.caption}>{curve.model === "current_holdings" ? "Heutiger Bestand rückgerechnet" : "Depotwert inkl. Geldflüssen"}
      {!graph.complete && " · Datenlücken"}{curve.data_status !== "fresh" && " · eingeschränkt"}
    </div>
  </>;
}
