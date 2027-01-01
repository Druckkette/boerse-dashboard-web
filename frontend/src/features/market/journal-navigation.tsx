import { ArrowDown } from "lucide-react";
import styles from "./market-journal.module.css";

export function JournalNavigation({ label, links, onNavigate }: {
  label: string;
  links: ReadonlyArray<{ href: string; label: string }>;
  onNavigate?: (href: string) => void;
}) {
  return <nav aria-label={label} className={`${styles.journal} ${styles.jumpNav}`}>
    <p className={styles.eyebrow}>Direkt zum Bereich</p>
    <ul>
      {links.map((link, index) => <li key={link.href}>
        <a href={link.href} onClick={() => onNavigate?.(link.href)}>
          <span className={styles.mono} aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
          <span>{link.label}</span>
          <ArrowDown size={15} aria-hidden="true" />
        </a>
      </li>)}
    </ul>
  </nav>;
}
