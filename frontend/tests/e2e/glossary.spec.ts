import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  // These checks only read existing data, including when run against a preview.
  await page.route("**/api/v1/**", route => route.request().method() === "GET" ? route.continue() : route.abort());
});

test("glossary is reachable, searchable and contains the reviewed explanations", async ({ page, isMobile }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  const response = await page.goto("/glossary");
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Glossar", exact: true })).toBeVisible();
  await page.getByRole("searchbox", { name: "Begriff oder Erklärung suchen" }).fill("Deemer Ratio");
  await expect(page.locator("dt").filter({ hasText: /^Deemer Ratio$/ })).toBeVisible();
  await expect(page.getByRole("main")).toContainText("zehn Handelstage");
  await page.getByRole("searchbox").fill("unbekannterbegriffxyz");
  await expect(page.getByText("Keine passenden Begriffe gefunden.", { exact: false })).toBeVisible();
  await page.getByRole("searchbox").fill("");
  if (isMobile) {
    await page.getByRole("button", { name: "Mehr", exact: true }).click();
    await expect(page.getByRole("dialog").getByRole("link", { name: "Glossar", exact: true })).toBeVisible();
  } else {
    await expect(page.locator("aside").getByRole("link", { name: "Glossar", exact: true })).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test("single terms support hover or touch and close on Escape and outside press", async ({ page, isMobile }) => {
  await page.goto("/");
  const term = page.getByRole("button", { name: "VIX", exact: true }).first();
  await expect(term).toBeVisible();
  await expect(term).toHaveCSS("text-decoration-style", "dashed");
  if (isMobile) await term.tap(); else await term.hover();
  const tooltip = page.getByRole("tooltip");
  await expect(tooltip).toBeVisible();
  await expect(tooltip).toContainText("30 Tage");
  const bounds = await tooltip.boundingBox();
  expect(bounds!.x).toBeGreaterThanOrEqual(0);
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.keyboard.press("Escape");
  await expect(tooltip).toHaveCount(0);
  await term.click();
  await expect(tooltip).toBeVisible();
  await page.getByRole("main").locator("h1").first().evaluate(node => node.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true })));
  await expect(tooltip).toHaveCount(0);
  expect(await page.locator("a button, button button").count()).toBe(0);
});

test("criterion question mark opens its own tooltip without toggling surrounding sections", async ({ page }) => {
  await page.goto("/market");
  const question = page.getByRole("button", { name: "Erklärung zu Deemer Ratio", exact: true }).first();
  await expect(question).toBeVisible();
  await question.click();
  await expect(page.getByRole("tooltip")).toContainText("1,97");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await question.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tooltip")).toBeVisible();
});

test("drivers and warnings explain complete rule names while preserving their measured values", async ({ page }) => {
  await page.route("**/api/v1/stocks/AAPL/assessment", async route => {
    const response = await route.fetch();
    const assessment = await response.json();
    assessment.drivers = [
      "RS-Bewertung >=80: RS: 96 (Elite)",
      "CMF Rating A oder B: CMF: +0.26 -> A (starke Akkumulation)",
      "Summe EPS letzte 4 Quartale > 0: 4.83",
      "EPS-Wachstum letzte 3 Quartale jeweils >=20% YoY: 2026 Q3 +25.0%, 2026 Q2 +28.0%, 2026 Q1 +22.0%",
    ];
    assessment.warnings = [
      "Abstand 21-EMA (<14%): +16.3% (Schwelle: ±14%)",
      "Fundamentaldaten sind noch nicht im Cache; Fundamental-Score neutral mit 50/100.",
      "Nächste Quartalszahlen am 2026-11-20 (4 Handelstage): erhöhtes Einstiegsrisiko.",
    ];
    await route.fulfill({ response, json: assessment });
  });
  await page.goto("/stocks/AAPL");
  for (const [name, description] of [
    [/Erklärung zu RS-Bewertung mindestens 80/, "stärksten Fünftel"],
    [/Erklärung zu CMF Rating A oder B/, "+0,20"],
    [/Erklärung zu Summe EPS letzte 4 Quartale mehr als 0/, "nicht, dass jedes einzelne Quartal"],
    [/Erklärung zu EPS-Wachstum letzte 3 Quartale/, "Ein starker Durchschnitt"],
    [/Erklärung zu Abstand 21-EMA/, "Sowohl weit darüber als auch weit darunter"],
    [/Erklärung zu Fundamentaldaten sind noch nicht/, "keine durchschnittliche Unternehmensqualität"],
    [/Erklärung zu Nächste Quartalszahlen am/, "Kurslücken"],
  ] as const) {
    await page.getByRole("button", { name }).first().click();
    await expect(page.getByRole("tooltip")).toContainText(description);
    await page.keyboard.press("Escape");
  }
  await expect(page.getByText("4.83", { exact: true })).toBeVisible();
  await expect(page.getByText("+25.0%", { exact: true })).toBeVisible();
  await expect(page.getByText("2026 Q3", { exact: true }).first()).toBeVisible();
  expect(await page.locator("a button, button button").count()).toBe(0);
});
