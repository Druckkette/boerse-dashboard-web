"use client";

import { MarketAmpelPanel } from "@/features/market/market-ampel-panel";
import { MarketBreadthOverviewPanel } from "@/features/market/market-breadth-overview-panel";
import { MarketCategorySection } from "@/features/market/market-category-section";
import {
  MarketRiskSectionsPanel,
  MarketSentimentPositioningPanel
} from "@/features/market/market-risk-sections-panel";
import { useState, Suspense } from "react";
import { JournalNavigation } from "@/features/market/journal-navigation";
import { useSearchParams } from "next/navigation";

const indexes = [
  { ticker: "^GSPC", label: "S&P500" },
  { ticker: "^IXIC", label: "NASDAQ" },
  { ticker: "^RUT", label: "Russell 2000" }
] as const;
const marketLinks = [
  { href: "#trend", label: "Trend-Ampel" },
  { href: "#context-scores", label: "Kontext-Scores" },
  { href: "#warnings", label: "Früh- und Warnzeichen" },
  { href: "#breadth", label: "Marktbreite" },
  { href: "#sentiment", label: "Stimmung" },
] as const;

export type MarketIndexTicker = (typeof indexes)[number]["ticker"];

export default function MarketPage() {
  return <Suspense fallback={<div className="dashboard-section">Marktübersicht wird geladen …</div>}><MarketContent /></Suspense>;
}

function MarketContent() {
  const params = useSearchParams();
  const requested = params.get("ticker");
  const initial = indexes.find((index) => index.ticker === requested)?.ticker ?? "^GSPC";
  return <MarketDashboard key={initial} initialTicker={initial} />;
}

function MarketDashboard({ initialTicker }: { initialTicker: MarketIndexTicker }) {
  const [ticker, setTicker] = useState<MarketIndexTicker>(initialTicker);

  return (
    <div className="space-y-4">
      <JournalNavigation label="Marktübersicht Bereiche" links={marketLinks} />
      <section id="trend" className="scroll-mt-36"><MarketAmpelPanel indexes={indexes} ticker={ticker} onTickerChange={setTicker} /></section>
      <section id="warnings" className="scroll-mt-36"><MarketRiskSectionsPanel ticker={ticker} /></section>
      <div id="breadth" className="scroll-mt-36"><MarketCategorySection
        marker="03"
        title="Marktbreite"
        description="Russell-vs-S&P, Equal-Weight-ETFs, A/D, Volumen, McClellan, NH/NL, MA-Teilnahme und Deemer Ratio."
      >
        <MarketBreadthOverviewPanel ticker={ticker} />
      </MarketCategorySection></div>
      <div id="sentiment" className="scroll-mt-36"><MarketCategorySection
        marker="04"
        title="Stimmungs- und Positionierungsindikatoren"
        description="VIX, VXX und Margin Debt als separate Sentiment- und Positionierungsprüfung."
      >
        <MarketSentimentPositioningPanel ticker={ticker} />
      </MarketCategorySection></div>
    </div>
  );
}
