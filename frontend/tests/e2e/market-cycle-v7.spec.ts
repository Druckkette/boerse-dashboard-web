import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const fixtures = Object.fromEntries([
  ["^IXIC", "nasdaq"], ["^GSPC", "sp500"], ["^RUT", "russell2000"]
].map(([ticker, name]) => [ticker, JSON.parse(readFileSync(path.join(process.cwd(), "tests/fixtures/market-v7", `${name}.json`), "utf8"))]));

for (const width of [320, 390, 1440]) {
  test(`v7 keeps confirmed status, quality and index cycles separate at ${width}px`, async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width, height: 1000 }, colorScheme: "dark",
      httpCredentials: { username: "owner", password: "test-only-private-password" } });
    const page = await context.newPage();
    const errors: string[] = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/v1/market/**", route => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/ampel")) return route.fulfill({ json: fixtures[url.searchParams.get("ticker") || "^GSPC"] });
      if (url.pathname.endsWith("/context-scores")) return route.fulfill({ json: {
        ticker: "^IXIC", as_of: "2026-11-12", version: "market_context_v2", scores: [], notes: [], informational_only: true
      } });
      return route.continue();
    });
    await page.goto("http://127.0.0.1:18300/market?ticker=%5EIXIC");
    await page.getByRole("button", { name: "NASDAQ", exact: true }).click();
    const trend = page.locator("#trend");
    await expect(trend.getByText("GRÜN - Aufwärtstrend bestätigt", { exact: true }).first()).toBeVisible();
    await expect(trend.getByRole("heading", { name: "Aufwärtstrend.", exact: true })).toBeVisible();
    const quality = trend.getByRole("region", { name: "Trendqualität", exact: true });
    await expect(quality).toContainText("Noch nicht vollständig bestätigt");
    await quality.getByText(/Strenge Trendprüfung im Detail/).click();
    await expect(quality.locator("li")).toHaveCount(8);
    await expect(quality.getByText("Drei Tagestiefs über 50-SMA", { exact: false })).toBeVisible();
    await expect(trend.getByText("FTD-Tief intraday unterschritten; der bestätigte Schlusskurs hält die Marke. Keine dauerhafte FTD-Negation.")).toBeVisible();
    const markers = trend.getByRole("region", { name: "Marken und Marktstruktur" });
    await expect(markers.getByText("Distribution im aktuellen Aufwärtszyklus", { exact: true })).toBeVisible();
    await expect(markers.locator("div").filter({ has: page.locator("dt", { hasText: "Distribution im aktuellen Aufwärtszyklus" }) }).locator("dd")).toHaveText("0");
    await expect(trend).toContainText("trend_ampel_v7");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
    await quality.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `/tmp/market-v7-quality-${width}.png` });
    await page.getByRole("button", { name: "S&P500", exact: true }).click();
    await expect(trend.getByText("ROT - Rallyversuch", { exact: true }).first()).toBeVisible();
    await expect(trend.getByRole("heading", { name: "Rallyversuch.", exact: true })).toBeVisible();
    await expect(trend.getByText("Noch kein Startschuss", { exact: true })).toBeVisible();
    expect(errors).toEqual([]);
    await context.close();
  });
}
