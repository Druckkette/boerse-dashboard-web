"use client";
import { Badge } from "@/components/studio/badge";

import {StockIntro} from "@/components/studio/stock";
import { useStudio, useProductUi } from "@/components/ui/ui-mode-provider";
import { ProductDetails } from "@/components/ui/product-details";
import { StockIdentity } from "./stock-identity";
import { StockNewsPanel } from "./stock-news-panel";
import { useMember } from "@/components/member";
import { useBetaMode } from "@/components/beta-mode-provider";
import { BetaStockDetailActions } from "./beta-stock-detail-actions";
import { BarChart3, Building2, ChartCandlestick, Gauge, TrendingUp } from "lucide-react";
import { useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { Institutional13FPanel } from "@/features/stocks/institutional-13f-panel";
import { IndustryGroupPanel } from "@/features/stocks/industry-group-panel";
import { StockAssessmentPanel } from "@/features/stocks/stock-assessment-panel";
import { StockDetailActions } from "@/features/stocks/stock-detail-actions";
import { StockFundamentalsPanel } from "@/features/stocks/stock-fundamentals-panel";
import { StockPricePanel } from "@/features/stocks/stock-price-panel";
import { StockRsPanel } from "@/features/stocks/stock-rs-panel";
import { StockSignalChangesPanel } from "@/features/stocks/stock-signal-changes-panel";
import { StockQuickActions } from "@/features/desk/stock-actions";
import journal from "@/features/market/market-journal.module.css";
import styles from "./stock-journal.module.css";

const tabs = [
  { key: "overview", label: "Übersicht", icon: Gauge },
  { key: "technical", label: "Technik", icon: TrendingUp },
  { key: "fundamental", label: "Fundamental", icon: BarChart3 },
  { key: "chart", label: "Chart", icon: ChartCandlestick },
  { key: "institutions", label: "Institutionen", icon: Building2 }
] as const;
type TabKey = (typeof tabs)[number]["key"];

export function StockDetailTabs({ ticker, reportAction }: { ticker: string; reportAction?: ReactNode }) {
  const product = useProductUi();
  const studio=useStudio();
  const beta = useBetaMode();
  const member=useMember();
  const refresh=member?<BetaStockDetailActions key={ticker} ticker={ticker} />:<StockDetailActions key={ticker} ticker={ticker} />;
  const params = useSearchParams();
  const requested = params.get("tab");
  const active = tabs.some(tab => tab.key === requested) ? requested as TabKey : "overview";
  const setActive = (key: TabKey) => { const next = new URLSearchParams(window.location.search); next.set("tab", key); window.history.pushState(null, "", `${window.location.pathname}?${next}`); };
  const actions = beta ? <BetaStockDetailActions key={ticker} ticker={ticker} /> : <StockQuickActions ticker={ticker} showQuote={!product} />;
  const news = <StockNewsPanel key={`stock-news:${ticker}`} ticker={ticker} />;
  const navigation=<>
    {product && <label className={`${journal.journal} ${styles.areaSelect} lg:hidden`}>Analysebereich<select aria-label="Aktienanalyse Bereich" className="input-dark" value={active} onChange={event=>setActive(event.target.value as TabKey)}>{tabs.map(tab=><option key={tab.key} value={tab.key}>{tab.label}</option>)}</select></label>}
    <nav aria-label="Aktienanalyse Bereiche" className={product ? `${journal.journal} ${styles.tabs} hidden lg:flex` : "sticky top-[var(--app-header-height,88px)] z-[8] flex gap-1 overflow-x-auto rounded-[12px] border border-[#e3e8ef] bg-white/95 p-1.5 shadow-sm backdrop-blur"}>
      {tabs.map((tab) => { const Icon = tab.icon; const selected = active === tab.key; return <button key={tab.key} aria-current={selected ? "page" : undefined} className={product ? styles.tab : `inline-flex h-9 min-w-fit items-center gap-2 rounded-[9px] px-3 text-sm font-semibold transition ${selected ? "bg-[#0f766e] text-white" : "text-[#687386] hover:bg-[#f3f6f8] hover:text-[#172033]"}`} type="button" onClick={() => setActive(tab.key)}><Icon size={15} aria-hidden="true" />{tab.label}</button>; })}
    </nav>
  </>;
  return <div className={product ? `${styles.board} ${styles.detail}` : "space-y-4"}>
    {studio?<StockIntro key={ticker} ticker={ticker} summary={active==="overview"} navigation={navigation}/>:product ? <StockIdentity ticker={ticker} reportAction={reportAction} /> :
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[#e3e8ef] bg-white px-4 py-3">
        <div className="flex flex-wrap items-baseline gap-3"><h1 className="flex items-center gap-2 text-2xl font-semibold text-[#172033]"><Badge ticker={ticker}/>{ticker}</h1><span className="text-xs font-medium uppercase tracking-wider text-[#687386]">Aktienanalyse</span></div>
        {reportAction}
      </header>}
    {studio&&<div className="studioReport">{reportAction}</div>}
    {!product && actions}
    {!studio && navigation}
    {!beta && !product && refresh}
    {!product && news}
    {active === "overview" ? <>{!product && <IndustryGroupPanel ticker={ticker} />}<StockAssessmentPanel ticker={ticker} mode="overview" />{product && <>{!studio&&<StockPricePanel ticker={ticker} title="Kurs und Relative Stärke" analysisView />}<ProductDetails title="Branche & Einordnung"><IndustryGroupPanel ticker={ticker} /></ProductDetails></>}<StockSignalChangesPanel ticker={ticker} /></> : null}
    {active === "technical" ? <><StockAssessmentPanel ticker={ticker} mode="technical" /><StockRsPanel ticker={ticker} /></> : null}
    {active === "fundamental" ? <StockFundamentalsPanel ticker={ticker} /> : null}
    {active === "chart" ? <StockPricePanel ticker={ticker} title="Kurs und Relative Stärke" analysisView /> : null}
    {active === "institutions" ? <Institutional13FPanel ticker={ticker} /> : null}
    {product && <>{news}<div id="aktien-aktionen" tabIndex={-1}>{actions}</div></>}
    {!beta && product && <ProductDetails title="Daten aktualisieren & weitere Aktionen">{refresh}</ProductDetails>}
  </div>;
}
