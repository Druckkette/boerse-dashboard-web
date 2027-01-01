import { expect, test } from "@playwright/test";

test.use({ httpCredentials: { username: "owner", password: "test-only-private-password", origin: "http://127.0.0.1:18300" } });

const origin = process.env.DAY_TEST_ORIGIN ?? "http://127.0.0.1:18300";

for (const mode of ["studio", "product", "journal", "classic"]) {
  for (const width of [360, 1440]) {
    test(`daily comparison, details and privacy · ${mode} · ${width}`, async ({ page }) => {
      await page.clock.setFixedTime(new Date("2026-10-06T15:22:00Z"));
      await page.setViewportSize({ width, height: 900 });
      await page.context().addCookies([{ name: "dashboard-ui", value: mode, url: origin }]);
      const errors: string[] = [];
      page.on("pageerror", error => errors.push(error.message));
      const position = { ticker: "SAMPLE", name: "Sample", shares: 10, entry_price: 90, current_price: 110,
        market_value: 1100, pnl_pct: 22.2, pnl_abs: 200, weight_pct: 52.38, status: "ok", currency: "EUR", stop_price: 85 };
      const day = { date: "2026-10-06", previous_dates: ["2026-10-05"], provisional: true,
        fetched_at: "2026-10-06T15:15:00Z", amount: 100, percent: 5, previous_value: 2000, flows: 0,
        contributions: { SAMPLE: 100 }, missing: [], carried: [] };
      const snapshot = { positions: [position], currency: "EUR", kpis: [], total_value: 2100,
        stop_coverage_total: 1, stop_coverage_count: 1, data_quality_status: "trusted",
        invested_value: 1100, cash_balance: 1000, day };
      const home = { market: { indices: [], logic: "ibd" }, errors: [], portfolio: { positions_count: 1 },
        watchlist: [], changes: [], review_positions_count: 0, industry_groups: [], opportunities: [], portfolio_alerts: [] };
      await page.route("**/api/v1/**", route => {
        const path = new URL(route.request().url()).pathname;
        if (path.endsWith("/home")) return route.fulfill({ json: home });
        if (path.endsWith("/portfolio/snapshot")) return route.fulfill({ json: snapshot });
        return route.fulfill({ status: 503, json: { detail: "Offline" } });
      });
      for (const path of ["/", "/portfolio"]) {
        await page.goto(origin + path);
        const summary = page.locator("summary").filter({ hasText: "Seit Schluss am 05.10.2026" }).first();
        await expect(summary).toContainText("Heute");
        await expect(summary).toContainText("+100,00");
        await expect(summary).toContainText("+5,00 %");
        await expect(summary).toContainText("17:15 Uhr");
        await summary.click();
        const details = summary.locator("..");
        await expect(details).toContainText("2.000,00");
        await expect(details).toContainText("SAMPLE");
        expect(await details.evaluate(el => el.getBoundingClientRect().right)).toBeLessThanOrEqual(width);
        if (mode === "studio") {
          const hide = page.getByRole("button", { name: "Depotbeträge ausblenden" }).first();
          await hide.click();
          await expect(details).toContainText("+5,00 %");
          await expect(details).not.toContainText(/100,00|2.000,00|SAMPLE/);
          await hide.click();
        }
      }
      if (mode === "studio") {
        await page.route("**/api/v1/portfolio/snapshot", route => route.fulfill({ json: {
          ...snapshot, day: { ...day, amount: null, percent: null, missing: ["DELAY"], contributions: { SAMPLE: -25 } },
        } }));
        await page.reload();
        const partial = page.locator("summary").filter({ hasText: "Vergleich fehlt für DELAY" });
        await expect(partial).toContainText("Teilsumme -25,00");
        await expect(partial).not.toContainText("%");
      }
      expect(errors).toEqual([]);
    });
  }
}
