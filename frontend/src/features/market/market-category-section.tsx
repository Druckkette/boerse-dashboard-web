
import { GlossaryLabel, GlossaryText } from "@/components/ui/explanation";
import type { ReactNode } from "react";
import styles from "./market-journal.module.css";

export function MarketCategorySection({ children, description, marker, title }: {
  children: ReactNode;
  description: string;
  marker: string;
  title: string;
}) {
  return <section className={styles.journal} aria-label={title}>
    <header className={`${styles.toolbar} ${styles.categoryHeader}`}>
      <span className={styles.mono} aria-hidden="true">{marker}</span>
      <div><h2><GlossaryLabel text={title} /></h2><p><GlossaryText text={description} /></p></div>
    </header>
    <div className={styles.content}>{children}</div>
  </section>;
}
