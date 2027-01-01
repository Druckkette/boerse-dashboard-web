import { test, expect } from "@playwright/test";

test.use({ httpCredentials: { username: "owner", password: "test-only-private-password", origin: "http://127.0.0.1:18300" } });

const origin = "http://127.0.0.1:18300";
const date = "2026-12-31";
const positions = ["AAA", "BBB", "CCC"].map((ticker, i) => ({
  ticker, name: ticker, currency: "EUR", current_price: 50, shares: 10, market_value: 500, entry_price: 48,
  weight_pct: 25, pnl_pct: 4, stop_price: i ? 46 : null, position_loss_risk: i ? 40 : null,
  daily_pnl_pct: [4, -2, 12][i], price_as_of: date, quote_as_of: date,
  quote_status: i === 2 ? "stale" : "current", status: "ok",
}));
const snapshot = {
  positions, currency: "EUR", total_value: 2000, invested_value: 1500, cash_balance: 500,
  day: { date, previous_dates: ["2026-12-30"], amount: null, percent: null, previous_value: null,
    contributions: { AAA: 18.52, BBB: -9.27 }, missing: ["CCC"], carried: [] },
  kpis: [], data_quality_status: "limited", stop_coverage_total: 3, stop_coverage_count: 2,
};
const events = [
  { ticker: "BBB", date: "2027-01-03", time: "amc", kind: "earnings" },
  { ticker: "AAA", date: "2027-01-14", date_conflict: true, kind: "earnings" },
  { ticker: "OUTSIDE", date: "2027-01-01", kind: "earnings" },
];

for (const mode of ["studio", "product", "journal", "classic"]) {
  test("portfolio overview shows partial risk, matched session and upcoming earnings in " + mode, async ({page}) => {
    await page.clock.setFixedTime(new Date("2027-01-01T10:00:00Z"));
    await page.setViewportSize({width: 360, height: 900});
    await page.context().addCookies([{name: "dashboard-ui", value: mode, url: origin}]);
    await page.route("**/api/v1/**", route => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/portfolio/snapshot")) return route.fulfill({ json: snapshot });
      if (url.pathname.endsWith("/desk/calendar")) return route.fulfill({ json: {rows: events} });
      return route.fulfill({status:503, json:{detail:"Offline"}});
    });
    await page.goto(origin+"/portfolio");
    const panel = page.getByRole("region", {name:"Depot im Blick"});
    await expect(panel).toContainText("Teilwert");
    await panel.getByRole("button", {name:/Stopprisiko/}).click();
    await expect(panel).toContainText("2,00 %");
    await expect(panel).toContainText("1 von 3 Positionen");
    await expect(panel).toContainText("40,00");
    await panel.getByRole("button", {name:/Tagesbewegung/}).click();
    await expect(panel).toContainText("31.12.2026");
    await expect(panel).toContainText("AAA +4,00 %");
    await expect(panel).toContainText("BBB -2,00 %");
    await expect(panel).toContainText("18,52");
    await expect(panel).not.toContainText("CCC");
    if (mode === "studio") {
      await page.getByRole("button", {name:"Depotbeträge ausblenden"}).first().click();
      await expect(panel).not.toContainText(/40,00|18,52|9,27|€/);
      await panel.getByRole("button", {name:/Stopprisiko/}).click();
      await expect(panel).not.toContainText(/40,00|€/);
    }
    await panel.getByRole("button", {name:/Quartalszahlen/}).click();
    await expect(panel).toContainText("Nachbörslich (US)");
    await expect(panel).toContainText("Abweichende Termine");
    await expect(panel).not.toContainText("OUTSIDE");
    expect(await panel.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  });
}
