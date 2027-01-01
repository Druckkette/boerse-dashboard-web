import { test } from "node:test";
import assert from "node:assert/strict";
import { portfolioStopRisk, portfolioEarnings, portfolioMovers } from "../src/features/portfolio/depot-review.ts";

const p = { ticker: "AAA", current_price: 50, currency: "USD", stop_price: 45,
  market_value: 500, base_market_value: 400, base_currency: "EUR", position_loss_risk: 50,
  quote_status: "current", quote_as_of: "2026-12-31", price_as_of: "2026-12-31", daily_pnl_pct: 3 };
const data = { total_value: 1000, currency: "EUR", positions: [p],
  max_depot_loss_available: true, max_depot_loss_abs: 40 };

test("stop risk includes cash in the denominator and groups lots in the base currency", () => {
  const full = portfolioStopRisk(data);
  assert.equal(full.complete, true);
  assert.equal(full.percent, 4);
  const partial = portfolioStopRisk({ ...data, positions: [
    p, { ...p, currency:"EUR", position_loss_risk: 10 },
    { ...p, ticker: "BBB", stop_price: null }, { ...p, ticker: "CCC", stop_price: 60, position_loss_risk: 0 },
    { ...p, ticker: "DDD", quote_status: "stale" }, { ...p, ticker: "EEE", base_market_value:null },
  ] });
  assert.equal(partial.complete, false);
  assert.equal(partial.covered, 3);
  assert.equal(partial.percent, 5);
  assert.deepEqual(partial.leaders, [["AAA", 50]]);
  assert.deepEqual(partial.reached, ["CCC"]);
  assert.deepEqual(partial.unpriced, ["DDD", "EEE"]);
  assert.deepEqual(partial.missing, ["BBB"]);
});

test("zero risk, incomplete data and an invalid denominator are distinct", () => {
  const hit = portfolioStopRisk({ ...data, positions: [{ ...p, stop_price: 51, position_loss_risk: 0 }], max_depot_loss_abs: 0 });
  assert.equal(hit.amount, 0);
  assert.equal(hit.percent, 0);
  assert.equal(portfolioStopRisk({ ...data, positions: [{...p, quote_status:"missing"}] }).amount, null);
  assert.equal(portfolioStopRisk({ ...data, data_quality_status: "blocked" }).amount, null);
  assert.equal(portfolioStopRisk({ ...data, total_value: 0 }).percent, null);
});

test("movers exclude old, missing and carried quotes, count flat prices and limit each side to three", () => {
  const result = portfolioMovers({day:{date:"2026-12-31", carried:["I"], missing:["J"]},positions:[
    ...[1,-6,-3,0,9,2,5,-4,40,-30].map((daily_pnl_pct,i)=>({...p, ticker:"ABCDEFGHIJ"[i],daily_pnl_pct})),
    p, p, {...p,ticker:"STALE",quote_status:"stale",daily_pnl_pct:35},
    {...p,ticker:"OLD",price_as_of:"2026-12-30",daily_pnl_pct:-20},
  ]});
  assert.deepEqual(result.gainers, [["E",9],["G",5],["AAA",3]]);
  assert.deepEqual(result.losers, [["B",-6],["H",-4],["C",-3]]);
  assert.equal(result.compared, 9);
  assert.equal(result.total,13);
  assert.equal(portfolioMovers(data).compared,0);
});

test("earnings stay in the current holdings and respect 7 and 35 days across the year boundary", () => {
  const event = (ticker,date,kind="earnings")=>({ ticker,date,kind });
  const result = portfolioEarnings(["A","B","C","D"].map(ticker=>({ticker})),[
    event("B","2027-01-08"), event("A","2027-01-07"), event("C","2027-02-04"),
    event("C","2027-02-05"), event("D","2026-12-31"), event("B","2027-01-11"),
    event("D","2026-12-30"), event("X","2027-01-01"), event("B","2027-01-01","dividend"),
  ],"2026-12-31");
  assert.deepEqual(result.ordered.map(e=>e.ticker),["D","A","B","C"]);
  assert.equal(result.ordered[2].date_conflict,true);
  assert.deepEqual([...result.week.keys()],["D","A"]);
});
