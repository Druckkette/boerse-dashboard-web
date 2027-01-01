import type { PortfolioPosition } from "@/lib/types/api";
import { stopDistance } from "./depot-review";
import styles from "./portfolio-journal.module.css";

export function StopDistance({ position }: { position: PortfolioPosition }) {
  const distance = stopDistance(position);
  if (distance == null) return null;
  const magnitude = Math.abs(distance);
  const amount = magnitude > 0 && magnitude < 0.01
    ? "< 0,01 %"
    : magnitude.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " %";
  const label = distance === 0 ? "Am Stopp" : distance < 0 ? "Unter Stopp" : "Abst. " + amount;
  const description = distance < 0 ? "Stopp unterschritten. Abstand zum Kurs " + amount
    : distance === 0 ? "Kurs am Stopp" : "Abstand zum Stopp vom aktuellen Kurs aus " + amount;
  return <small className={styles.stopDistance} data-reached={distance <= 0} title={description}>
    {label}
  </small>;
}
