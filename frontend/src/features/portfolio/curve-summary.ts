import type { PortfolioCurvePoint } from "@/lib/types/api";

function isIndex(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value) && value > 0;
}

export function summarizeDepotCurve(points: PortfolioCurvePoint[]) {
  const observed = points.flatMap(point => point.valuation_complete !== false && isIndex(point.portfolio_index)
    ? [{ date: point.date, index: point.portfolio_index, benchmark: point.sp500_index }] : []);
  const first = observed[0];
  const last = observed.at(-1);
  if (!first || !last || first.date === last.date) return null;

  const returnPct = (last.index / first.index - 1) * 100;
  const relativePp = isIndex(first.benchmark) && isIndex(last.benchmark)
    ? returnPct - (last.benchmark / first.benchmark - 1) * 100 : null;
  let peak = first.index;
  let drawdownPct = 0;
  for (const { index: value } of observed) {
    peak = Math.max(peak, value);
    drawdownPct = Math.min(drawdownPct, (value / peak - 1) * 100);
  }

  return { from: first.date, to: last.date, returnPct, relativePp, drawdownPct, covered: observed.length, total: points.length };
}
