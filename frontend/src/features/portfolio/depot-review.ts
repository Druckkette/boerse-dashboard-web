import type { CalendarEvent } from "@/lib/desk";
import type { PortfolioPosition, PortfolioSnapshot } from "@/lib/types/api";

export type PositionFilter = "all" | "stop-hit" | "missing-stop" | "review" | "quotes" | "earnings";

export function shortDepotDate(value?: string | null) {
  return value ? `${value.slice(8, 10)}.${value.slice(5, 7)}.${value.slice(0, 4)}` : "–";
}

export function unitPrice(position: PortfolioPosition) {
  return position.quote_status !== "missing" && position.current_price > 0
    ? position.current_price
    : null;
}

// Match portfolio analysis. Never treat an entry-price fallback as a stop hit.
export function stopDistance(position: PortfolioPosition) {
  const price = unitPrice(position);
  const stop = position.stop_price;
  if (position.quote_status !== "current" || price == null || !Number.isFinite(price)
      || stop == null || !Number.isFinite(stop) || stop <= 0) return null;
  return (price - stop) / price * 100;
}

export function needsQuoteReview(position: PortfolioPosition) {
  return position.quote_status === "stale" || position.quote_status === "missing" || position.entry_price <= 0 || position.current_price <= 0;
}

export function matchesPositionFilter(position: PortfolioPosition, filter: PositionFilter, earnings: ReadonlyMap<string, CalendarEvent>) {
  switch (filter) {
    case "stop-hit": return (stopDistance(position) ?? Infinity) <= 0;
    case "missing-stop": return position.stop_price == null;
    case "quotes": return needsQuoteReview(position);
    case "earnings": return earnings.has(position.ticker);
    case "review": return position.status !== "ok" || needsQuoteReview(position);
    default: return true;
  }
}

export function dailyComparisonLabel(positions: PortfolioPosition[]) {
  const pairs = new Set(positions.flatMap(position =>
    position.daily_pnl_abs != null && position.previous_close_date && position.price_as_of
      ? [`${shortDepotDate(position.previous_close_date)} → ${shortDepotDate(position.price_as_of)}`] : []
  ));
  if (pairs.size > 1) return "Vergleichstage je Position unterschiedlich";
  return pairs.values().next().value ?? "";
}

export function portfolioStopRisk(data: PortfolioSnapshot) {
  const missing: string[] = [];
  const unpriced: string[] = [];
  const reached: string[] = [];
  const amounts = new Map<string, number>();
  let covered = 0;
  for (const p of data.positions) {
    if (p.stop_price == null || !(p.stop_price > 0)) {
      missing.push(p.ticker);
      continue;
    }
    const distance = stopDistance(p);
    if (distance == null || p.position_loss_risk == null || !Number.isFinite(p.position_loss_risk)) {
      unpriced.push(p.ticker);
      continue;
    }
    // The per-position loss is in the instrument currency. Use the same
    // conversion already applied to the position in this snapshot.
    const fx = p.currency === data.currency ? 1
      : p.base_currency === data.currency && p.base_market_value != null && p.market_value > 0
        ? p.base_market_value / p.market_value : null;
    if (fx == null || !Number.isFinite(fx) || fx <= 0) {
      unpriced.push(p.ticker);
      continue;
    }
    covered++;
    if (distance <= 0) reached.push(p.ticker);
    else amounts.set(p.ticker, (amounts.get(p.ticker) ?? 0) + p.position_loss_risk * fx);
  }
  const leaders = [...amounts.entries()].sort((a, b) => b[1] - a[1]);
  const complete = covered === data.positions.length && data.max_depot_loss_available === true;
  const amount = !covered || data.data_quality_status === "blocked" ? null
    : complete ? data.max_depot_loss_abs ?? null : leaders.reduce((sum, [, risk]) => sum + risk, 0);
  const percent = amount != null && data.total_value > 0 ? amount / data.total_value * 100 : null;
  return { amount, percent, complete, covered, missing, unpriced, reached, leaders };
}

export function portfolioMovers(data: PortfolioSnapshot) {
  const { day, positions } = data;
  const all = new Set(positions.map(p => p.ticker));
  const rates = new Map<string, number>();
  for (const p of positions) {
    if (!day || p.quote_status !== "current" || p.price_as_of !== day.date || p.quote_as_of !== day.date
        || day.carried.includes(p.ticker) || day.missing.includes(p.ticker)
        || p.daily_pnl_pct == null || !Number.isFinite(p.daily_pnl_pct)) continue;
    rates.set(p.ticker, p.daily_pnl_pct);
  }
  const ranked = [...rates.entries()].sort(([a, x], [b, y]) => y - x || a.localeCompare(b));
  return {
    gainers: ranked.filter(([, pct]) => pct > 0).slice(0, 3),
    losers: ranked.filter(([, pct]) => pct < 0).reverse().slice(0, 3),
    compared: rates.size, total: all.size,
  };
}

export const earningsWindow = 35;

export function portfolioEarnings(positions: PortfolioPosition[], events: CalendarEvent[], today: string) {
  const held = new Set(positions.map(p => p.ticker));
  const upcoming = new Map<string, CalendarEvent>();
  const start = Date.parse(today);
  const offset = (date: string) => (Date.parse(date) - start) / 86_400_000;
  for (const event of events) {
    const days = offset(event.date);
    if (event.kind !== "earnings" || !held.has(event.ticker) || !Number.isFinite(days)
      || days < 0 || days > earningsWindow) continue;
    const prior = upcoming.get(event.ticker);
    const first = !prior || event.date < prior.date ? event : prior;
    upcoming.set(event.ticker, prior && (prior.date !== event.date || prior.date_conflict || event.date_conflict)
      ? { ...first, date_conflict: true } : first);
  }
  const ordered = [...upcoming.values()].sort((a,b) => a.date.localeCompare(b.date) || a.ticker.localeCompare(b.ticker));
  const week = new Map(ordered.filter(e => offset(e.date) <= 7).map(e => [e.ticker, e]));
  return { ordered, week };
}
