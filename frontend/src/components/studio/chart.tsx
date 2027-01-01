"use client";
import { useEffect, useId, useRef, useState } from "react";
import { storageKey } from "@/lib/member-storage";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type {
  PriceBarPoint,
  PriceRange,
  PortfolioCurve,
  PortfolioPosition,
} from "@/lib/types/api";
import { Spark } from "@/features/home/overview-chart";

export const num = (v: number | null | undefined, d = 2) =>
  v == null || !Number.isFinite(v)
    ? "–"
    : v.toLocaleString("de-DE", {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      });
export const percent = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v) ? "–" : (v > 0 ? "+" : "") + num(v) + " %";
export const tone = (v: number | null | undefined) =>
  !v ? "" : v > 0 ? "up" : "down";
export const date = (v?: string | null) =>
  v ? v.slice(0, 10).split("-").reverse().join(".") : "–";
export const money = (v: number | null | undefined, currency?: string) =>
  v == null ? "–" : num(v) + " " + (currency === "EUR" ? "€" : currency || "");
export const baseValue = (p: PortfolioPosition, c?: string) =>
  p.base_market_value ?? (p.currency === c || !c ? p.market_value : null);
export function useChartRange<T extends number | string>(
  key: string,
  initial: T,
  choices: T[],
) {
  const [value, set] = useState<T>(() => {
    if (typeof window !== "undefined")
      try {
        const saved = sessionStorage.getItem(storageKey(key));
        return choices.find((v) => String(v) === saved) ?? initial;
      } catch {}
    return initial;
  });
  function select(next: T) {
    set(next);
    try {
      sessionStorage.setItem(storageKey(key), String(next));
    } catch {}
  }
  return [value, select] as const;
}
export function useHistory(ticker: string, range: PriceRange, enabled = true) {
  return useQuery({
    queryKey: ["stock-prices", ticker, range],
    queryFn: () => api.stockPrices(encodeURIComponent(ticker), range),
    staleTime: 180000,
    refetchInterval: 300000,
    enabled,
    retry: false,
  });
}
export function Mini({ ticker }: { ticker: string }) {
  const ref = useRef<HTMLSpanElement>(null),
    [ready, enable] = useState(false);
  useEffect(() => {
    const el = ref.current!;
    const io = new IntersectionObserver((rows) => {
      if (rows[0]?.isIntersecting) {
        enable(true);
        io.disconnect();
      }
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const q = useHistory(ticker, "1m", ready);
  return (
    <span ref={ref} className="mini">
      {q.data?.data_status === "fresh" && q.data.points.length > 1 ? (
        <Spark
          label={ticker + " · 1 Monat bis " + date(q.data.last_date)}
          values={q.data.points.map((p) => p.close)}
        />
      ) : q.isFetched ? (
        "–"
      ) : (
        ""
      )}
    </span>
  );
}
export type Point = {
  date: string;
  value: number | null;
  comparison?: number | null;
  bar?: PriceBarPoint;
};
export function curveSeries(curve?: PortfolioCurve) {
  const data = curve?.points ?? [];
  const clean = data.map((p) => ({
    ...p,
    portfolio_index: p.valuation_complete === false ? null : p.portfolio_index,
  }));
  const first = clean.findIndex(
    (p) => p.portfolio_index != null && p.portfolio_index > 0,
  );
  const start = clean[first];
  if (!start) return [];
  const benchmarkBase = start.sp500_index;
  return clean
    .slice(first)
    .map((p) => ({
      date: p.date,
      value:
        p.portfolio_index == null
          ? null
          : 100 * (p.portfolio_index / start.portfolio_index! - 1),
      comparison:
        p.sp500_index == null || !benchmarkBase || benchmarkBase < 0
          ? null
          : 100 * (p.sp500_index / benchmarkBase - 1),
    }));
}
export function Plot({
  points,
  unit = "",
  candles = false,
  compare = false,
  label,
}: {
  points: Point[];
  unit?: string;
  candles?: boolean;
  compare?: boolean;
  label: string;
}) {
  const area = useRef<HTMLDivElement>(null),
    id = useId().replaceAll(":", ""),
    [size, set] = useState([700, 265]),
    [cursor, hover] = useState<number | null>(null);
  const available = points.filter((p) => p.value != null).length >= 2;
  useEffect(() => {
    if (!area.current) return;
    const observer = new ResizeObserver(([e]) =>
      set([e.contentRect.width, e.contentRect.height]),
    );
    observer.observe(area.current!);
    return () => observer.disconnect();
  }, [available]);
  const [w, H] = size,
    n = points.length,
    index = Math.min(cursor ?? n - 1, n - 1),
    active = points[index];
  if (!available)
    return (
      <div className="empty">
        Für diesen Zeitraum fehlen vergleichbare Werte.
      </div>
    );
  const values = points
    .flatMap((p) => [
      p.value,
      compare ? p.comparison : null,
      candles ? p.bar?.low : null,
      candles ? p.bar?.high : null,
    ])
    .filter((v): v is number => v != null && Number.isFinite(v));
  const low = Math.min(...values),
    high = Math.max(...values);
  const stride = (high - low || Math.max(Math.abs(high) * 0.02, 1)) / 3.6;
  const base = 10 ** Math.floor(Math.log10(stride));
  const step =
    ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((s) => s * base >= stride) ??
      10) * base;
  const min = Math.floor((low - 0.05 * step) / step) * step,
    max = Math.ceil((high + 0.05 * step) / step) * step;
  const count = Math.round((max - min) / step),
    ticks = w < 480 ? 4 : 6;
  const axis = (v: number) =>
    num(v, Math.max(0, Math.min(5, 1 - Math.floor(Math.log10(step))))).replace(
      /,0+$/,
      "",
    ) + (unit === "%" ? " %" : "");
  const W = Math.max(
      50,
      w - Math.max(49, 8 * Math.max(axis(min).length, axis(max).length) + 8),
    ),
    bottom = H - 32;
  const x = (i: number) => 4 + ((W - 8) * i) / (n - 1),
    y = (v: number) => 13 + ((max - v) / (max - min)) * (bottom - 13);
  const line = (k: "value" | "comparison") =>
    points
      .map((p, i) =>
        p[k] == null
          ? ""
          : (points[i - 1]?.[k] == null ? "M" : "L") +
            x(i).toFixed(2) +
            " " +
            y(p[k]!).toFixed(2),
      )
      .join("");
  const valueText =
    unit === "%" ? percent(active.value) : money(active.value, unit);
  const tip = date(active.date) + " · " + valueText;
  const move = (e: React.PointerEvent) => {
    const dx = e.clientX - e.currentTarget.getBoundingClientRect().left;
    hover(
      Math.max(0, Math.min(n - 1, Math.round(((dx - 4) / (W - 8)) * (n - 1)))),
    );
  };
  const color = "var(--graph)";
  const end = points.at(-1)?.value;
  const barWidth = Math.min(11, Math.max(1, (W / n) * 0.72));
  return (
    <div
      ref={area}
      className="chart"
      role="slider"
      aria-label={label}
      tabIndex={0}
      aria-valuetext={tip}
      aria-valuemin={0}
      aria-valuemax={n - 1}
      aria-valuenow={index}
      onPointerDown={move}
      onPointerMove={move}
      onPointerLeave={(e) => {
        if (e.pointerType === "mouse") hover(null);
      }}
      onBlur={() => hover(null)}
      onFocus={() => hover((i) => i ?? n - 1)}
      onKeyDown={(e) => {
        const target = (
          {
            Home: 0,
            End: n - 1,
            ArrowRight: index + 1,
            ArrowLeft: index - 1,
            ArrowUp: index + 1,
            ArrowDown: index - 1,
          } as Record<string, number>
        )[e.key];
        if (e.key === "Escape") hover(null);
        if (target != null) {
          e.preventDefault();
          hover(Math.max(0, Math.min(n - 1, target)));
        }
      }}
    >
      <svg viewBox={`0 0 ${w} ${H}`} aria-hidden="true">
        <defs>
          <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
            <stop stopColor={color} stopOpacity=".17" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {Array.from({ length: count + 1 }, (_, i) => min + i * step).map(
          (t) => (
            <g key={t}>
              <path
                stroke="var(--line)"
                strokeDasharray="3 4"
                d={`M0 ${y(t)}H${W}`}
              />
              <text textAnchor="end" x={w} y={y(t) + 4}>
                {axis(t)}
              </text>
            </g>
          ),
        )}
        {Array.from({ length: Math.min(ticks, n) }, (_, i) =>
          Math.round((i * (n - 1)) / (Math.min(ticks, n) - 1)),
        ).map((i) => (
          <text
            key={i}
            x={x(i)}
            y={H - 5}
            textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"}
          >
            {n > 150
              ? points[i].date.slice(5, 7) + "/" + points[i].date.slice(2, 4)
              : date(points[i].date).slice(0, 6)}
          </text>
        ))}
        {compare && (
          <path
            d={line("comparison")}
            stroke="#93a2b4"
            fill="none"
            strokeWidth="1.7"
            strokeDasharray="5 4"
          />
        )}
        {candles ? (
          points.map((p, i) => {
            const b = p.bar;
            if (
              !b ||
              b.open == null ||
              b.high == null ||
              b.low == null ||
              p.value == null
            )
              return null;
            const c = b.close >= b.open ? "var(--gain)" : "var(--loss)";
            return (
              <g key={p.date}>
                <path stroke={c} d={`M${x(i)} ${y(b.high)}V${y(b.low)}`} />
                <rect
                  x={x(i) - barWidth / 2}
                  y={y(Math.max(b.open, b.close))}
                  width={barWidth}
                  height={Math.max(1, Math.abs(y(b.close) - y(b.open)))}
                  fill={c}
                />
              </g>
            );
          })
        ) : (
          <>
            {points.every((p) => p.value != null) && (
              <path d={line("value") + `V${bottom}H4Z`} fill={`url(#${id})`} />
            )}
            <path
              d={line("value")}
              fill="none"
              stroke={color}
              strokeLinejoin="round"
              strokeLinecap="round"
              strokeWidth={2.25}
            />
            {end != null && (
              <g>
                <circle
                  cx={x(n - 1)}
                  cy={y(end)}
                  r={9}
                  fill={color}
                  opacity=".13"
                />
                <circle
                  cx={x(n - 1)}
                  cy={y(end)}
                  r="5"
                  fill={color}
                  stroke="var(--base)"
                  strokeWidth="2"
                />
              </g>
            )}
          </>
        )}
        {cursor != null && (
          <g>
            <path
              d={`M${x(index)} 12V${bottom}`}
              stroke="var(--muted)"
              strokeDasharray="3 3"
            />
            {active.value != null && (
              <circle
                cx={x(index)}
                cy={y(active.value)}
                r={5}
                fill={color}
                stroke="var(--base)"
                strokeWidth={2}
              />
            )}
          </g>
        )}
      </svg>
      {cursor != null && (
        <div
          className="chartTip"
          style={
            x(index) < w * 0.5
              ? { left: x(index) + 6 }
              : { right: w - x(index) + 6 }
          }
        >
          {date(active.date)}
          <b>{valueText}</b>
          {compare && <>S&P 500 {percent(active.comparison)}</>}
        </div>
      )}
    </div>
  );
}
