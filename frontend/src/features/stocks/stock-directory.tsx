"use client";

import { useProductUi } from "@/components/ui/ui-mode-provider";
import { JournalNavigation } from "@/features/market/journal-navigation";
import journal from "@/features/market/market-journal.module.css";
import { RsRankingPanel } from "./rs-ranking-panel";
import { StockAssessmentRankingPanel } from "./stock-assessment-ranking-panel";
import { StockComparePanel } from "./stock-compare-panel";
import { StockSearchPanel } from "./stock-search-panel";
import { TopDailyStocksPanel } from "./top-daily-stocks-panel";
import { WeightPreview } from "./weight-preview";
import styles from "./stock-journal.module.css";

const links = [
  { href: "#aktie-suchen", label: "Aktie finden" },
  { href: "#top-daily", label: "Tagesauswahl" },
  { href: "#aktien-recherche", label: "Vergleich & Ranglisten" },
];

export function StockDirectory() {
  const product = useProductUi();
  if (!product) return <div className="space-y-4">
    <StockSearchPanel />
    <TopDailyStocksPanel />
    <StockComparePanel />
    <StockAssessmentRankingPanel />
    <WeightPreview />
    <RsRankingPanel />
  </div>;

  return <div className={styles.board}>
    <StockSearchPanel />
    <JournalNavigation label="Aktienbereiche" links={links} />
    <TopDailyStocksPanel />
    <section id="aktien-recherche" className={`${journal.journal} ${styles.research}`} aria-labelledby="stock-research-title">
      <header className={styles.sectionHeader}>
        <div>
          <p className={journal.eyebrow}>02 · Recherche</p>
          <h2 id="stock-research-title" className={styles.title}>Vergleich & Ranglisten</h2>
          <p className={journal.muted}>Titel nebeneinander prüfen, das Universum filtern oder relative Stärke vergleichen.</p>
        </div>
      </header>
      <StockComparePanel />
      <StockAssessmentRankingPanel />
      <RsRankingPanel />
      <WeightPreview />
    </section>
  </div>;
}
