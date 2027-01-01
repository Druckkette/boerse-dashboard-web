import { test, expect } from "@playwright/test";

test.use({ httpCredentials: { username: "owner", password: "test-only-private-password", origin: "http://127.0.0.1:18300" } });

for (const width of [360, 1440]) {
  test(`studio index signals use separate confirmed sessions at ${width}px`, async ({ page }) => {
    await page.setViewportSize({width,height:900});
    const origin = "http://127.0.0.1:18300";
    await page.context().addCookies([{name:"dashboard-ui",value:"studio",url:origin}]);
    const index = {
      phase: "gruen", phase_status: "available", phase_as_of: "2026-10-08",
      status: "available", market_status: "confirmed_uptrend", last_changed_at: "2026-09-10",
      quote: { price: 6000, change_pct: -1.12, kind: "intraday", as_of: "2026-10-09", status: "available" },
      powertrend: { enabled: true, state: "on" },
      trend_quality: {as_of:"2026-10-08",passed_count:4,total_count:8},
    };
    const market = {
      logic:"ibd", session:{phase:"open",last_completed_as_of:"2026-10-08"},
      indices:[
        {...index,ticker:"^GSPC",label:"S&P 500"},
        {...index,ticker:"^IXIC",label:"Nasdaq Composite",phase_as_of:"2026-10-07",phase_status:"stale"},
        {...index,ticker:"^RUT",label:"Russell 2000",phase_status:"partial"},
      ],
    };
    await page.route("**/api/v1/**", route => {
      const url = new URL(route.request().url());
      const json = url.pathname.endsWith("/home")
        ? {market,errors:[],portfolio:{positions_count:0},changes:[],review_positions_count:2,watchlist:[],portfolio_alerts:[{ticker:"MSFT",category:"data"},{ticker:"MSFT",category:"observe"},{ticker:"GOOGL",category:"action"}]}
        : url.pathname.endsWith("/snapshot") ? {positions:[],kpis:[],total_value:0} : {points:[]};
      return route.fulfill({ json });
    });
    await page.goto(origin+"/");
    const strip=page.getByRole("region",{name:"Trendampeln"});
    const sp=strip.getByRole("link",{name:/S&P 500/});
    for (const {ticker} of market.indices) {
      await expect(strip.getByText(ticker, {exact:true})).toBeVisible();
    }
    const tickers=page.locator(".reviewTickers");
    await expect(tickers.locator(":scope > span")).toHaveText(["MSFT","GOOGL"]);
    await expect(sp).toContainText("Grün · Aufwärtstrend");
    await expect(sp).toContainText("Ampel vom 08.10.2026");
    await expect(sp).toContainText("Zwischenstand 09.10.");
    await expect(sp).toContainText("-1,12 %");
    await expect(sp).toContainText("Trendqualität 4/8");
    await expect(sp).toContainText("Powertrend aktiv");
    const nasdaq=strip.getByRole("link",{name:/Nasdaq Composite/});
    await expect(nasdaq).toHaveAttribute("href","/market?ticker=%5EIXIC");
    await expect(nasdaq).toContainText("Ampel veraltet");
    await expect(nasdaq).not.toContainText(/Grün|Powertrend aktiv|Trendqualität/);
    await expect(strip.getByRole("link",{name:/Russell 2000/})).toContainText("Ampel unvollständig");
    await expect(strip.getByRole("link",{name:"IBD-Logik"})).toHaveAttribute("href","/settings#marktampel");
    const toggle=strip.getByRole("button",{name:"Details"});
    await expect(toggle).toHaveAttribute("aria-expanded","false");
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded","true");
    if (width === 360) await expect(sp.locator(".mobileQuality")).toHaveText("Trendqualität 4/8");
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded","false");
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}

test("studio index layout persists, respects privacy and resets independently of the sidebar",async({page})=>{
  const origin="http://127.0.0.1:18300";
  await page.context().addCookies([{ name:"dashboard-ui",value:"studio",url:origin }]);
  await page.setViewportSize({width:1440,height:960});
  const writes:string[]=[];
  await page.route("**/api/v1/**",route=>{
    if(route.request().method()!=="GET") writes.push(route.request().url());
    const path=new URL(route.request().url()).pathname;
    const json=path.endsWith("/home")
      ? {market:{logic:"ibd",indices:[]},errors:[],portfolio:{positions_count:0},changes:[],review_positions_count:0,watchlist:[]}
      : path.endsWith("/snapshot") ? {positions:[],kpis:[],total_value:0} : {points:[]};
    return route.fulfill({json});
  });
  await page.goto(origin+"/");
  const button=(name:string)=>page.getByRole("button",{name,exact:true});
  const modules=page.locator("[data-module]");
  await expect(modules.first()).toHaveAttribute("data-module","markets");
  await button("Seitenleiste einklappen").click();
  await button("Übersicht anpassen").click();
  const rows=page.locator(".moduleEditor li");
  await rows.nth(1).locator(".grip").dragTo(rows.first());
  await expect(modules.first()).toHaveAttribute("data-module","balance");
  await page.getByRole("switch",{name:"Heute im Blick"}).click();
  await button("Fertig").click();
  await page.reload();
  await expect(button("Seitenleiste ausklappen")).toBeVisible();
  await expect(modules.first()).toHaveAttribute("data-module","balance");
  await expect(page.locator("#handlungsbedarf")).toHaveCount(0);
  await page.setViewportSize({width:360,height:800});
  await button("Konto und Darstellung").click();
  await page.getByRole("switch",{name:"Depotbeträge ausblenden"}).click();
  await page.getByRole("dialog").getByRole("button",{name:"Übersicht anpassen"}).click();
  await button("Trendampeln nach oben").click();
  await expect(modules.first()).toHaveAttribute("data-module","markets");
  await button("Zurücksetzen").click();
  await button("Fertig").click();
  await expect(page.locator("#handlungsbedarf")).toBeVisible();
  await expect(page.locator(".studioExtra")).toHaveCount(0);
  await expect(page.getByRole("button",{name:/Depotbeträge verborgen/})).toBeVisible();
  await page.setViewportSize({width:1440,height:960});
  await expect(button("Seitenleiste ausklappen")).toBeVisible();
  expect(writes).toEqual([]);
});
