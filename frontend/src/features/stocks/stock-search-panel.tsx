"use client";
import { GlobalStockSearch } from "@/components/ui/header-tools";
import { useProductUi } from "@/components/ui/ui-mode-provider";
import journal from "@/features/market/market-journal.module.css";
import styles from "./stock-journal.module.css";

export function StockSearchPanel() {
  const product = useProductUi();
  if (product) return <section id="aktie-suchen" className={`${journal.journal} ${styles.search}`} aria-labelledby="stock-search-title">
    <div>
      <p className={journal.eyebrow}>Aktienuniversum</p>
      <h1 id="stock-search-title" className={styles.title}>Aktie finden</h1>
      <p className={journal.muted}>Nach Ticker oder Unternehmen suchen und die Analyse öffnen.</p>
    </div>
    <GlobalStockSearch label="Aktie für Bewertung suchen" />
  </section>;
  return <section className="dashboard-section"><h2 className="font-semibold">Aktie bewerten</h2><p className="mb-3 mt-1 text-sm text-[#687386]">Ticker oder Firmenname im gesamten gespeicherten Universum suchen.</p><GlobalStockSearch label="Aktie für Bewertung suchen" /></section>;
}
