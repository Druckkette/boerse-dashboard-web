import { test } from "node:test";
import assert from "node:assert/strict";
import { summarizeDepotCurve } from "../src/features/portfolio/curve-summary.ts";
import { dailyComparisonLabel, matchesPositionFilter, stopDistance, unitPrice } from "../src/features/portfolio/depot-review.ts";

test("position filters distinguish missing stops, stale quotes and upcoming earnings", () => {
  const position = { ticker: "TEST", entry_price: 12, current_price: 15, stop_price: 11, status: "ok", quote_status: "current" };
  const earnings = new Map([["TEST", { date: "2026-11-12" }]]);
  assert.equal(matchesPositionFilter(position, "missing-stop", earnings), false);
  assert.equal(matchesPositionFilter({ ...position, stop_price: null }, "missing-stop", earnings), true);
  assert.equal(matchesPositionFilter(position, "quotes", earnings), false);
  assert.equal(matchesPositionFilter({ ...position, quote_status: "stale" }, "quotes", earnings), true);
  assert.equal(matchesPositionFilter({ ...position, quote_status: "missing" }, "quotes", earnings), true);
  assert.equal(matchesPositionFilter(position, "earnings", earnings), true);
  assert.equal(matchesPositionFilter({ ...position, ticker: "OTHER" }, "earnings", earnings), false);
});

test("daily comparison dates come from actual reference closes", () => {
  const friday = { daily_pnl_abs: 0, previous_close_date: "2026-11-05", price_as_of: "2026-11-06" };
  assert.equal(dailyComparisonLabel([friday]), "05.11.2026 → 06.11.2026");
  assert.equal(dailyComparisonLabel([{ ...friday, daily_pnl_abs: null }]), "");
  assert.equal(dailyComparisonLabel([friday, { ...friday, previous_close_date: "2026-11-04" }]), "Vergleichstage je Position unterschiedlich");
});

test("curve compares matching dates and measures drawdown across observed points", () => {
  const points = [
    { date: "2026-11-01", portfolio_index: null, sp500_index: 98 },
    { date: "2026-11-02", portfolio_index: 100, sp500_index: 100 },
    { date: "2026-11-03", portfolio_index: 120, sp500_index: 103 },
    { date: "2026-11-04", portfolio_index: 80, sp500_index: 106, valuation_complete: false },
    { date: "2026-11-05", portfolio_index: 90, sp500_index: 108 },
    { date: "2026-11-06", portfolio_index: 110, sp500_index: 105 },
  ];
  const summary = summarizeDepotCurve(points);
  assert.equal(summary.from, "2026-11-02");
  assert.equal(summary.to, "2026-11-06");
  assert.equal(summary.covered, 4);
  assert.equal(summary.total, 6);
  assert.ok(Math.abs(summary.returnPct - 10) < 1e-8);
  assert.ok(Math.abs(summary.relativePp - 5) < 1e-8);
  assert.equal(summary.drawdownPct, -25);
  assert.equal(summarizeDepotCurve(points.slice(0, 2)), null);
  assert.equal(summarizeDepotCurve([...points, { date: "2026-11-09", portfolio_index: 100 }]).relativePp, null);
});


test("the unit price uses the quote, never a missing quote's entry-price fallback", () => {
  const position = { current_price: 27, entry_price: 20, market_value: 270, stop_price: 24 };
  assert.equal(unitPrice({ ...position, quote_status: "current" }), 27);
  assert.equal(unitPrice({ ...position, quote_status: "stale" }), 27);
  assert.equal(unitPrice({ ...position, quote_status: "missing", current_price: 20 }), null);
  assert.equal(unitPrice({ ...position, current_price: 0 }), null);
});

test("the stop is compared with the current quote and stale or missing quotes never trigger hits", () => {
  const holding = { current_price: 80, stop_price: 76, quote_status: "current" };
  const hit = changes => matchesPositionFilter({ ...holding, ...changes }, "stop-hit", new Map());
  assert.equal(stopDistance(holding), 5);
  assert.equal(hit({}), false);
  assert.equal(hit({ stop_price: 80 }), true);
  assert.equal(hit({ stop_price: 82 }), true);
  for (const changes of [{ stop_price: null }, { stop_price: 0 }, { current_price: 0 },
    { current_price: 74, quote_status: "missing" }, { current_price: 74, quote_status: "stale" }]) {
    assert.equal(stopDistance({ ...holding, ...changes }), null);
    assert.equal(hit(changes), false);
  }
});
