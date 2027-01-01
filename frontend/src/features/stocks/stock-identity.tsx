"use client";
import { Badge } from "@/components/studio/badge";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { StatusChip } from "@/components/ui/status-chip";
import journal from "@/features/market/market-journal.module.css";
import { api } from "@/lib/api/client";
import { formatMoney, formatDateTime } from "@/lib/format";
import styles from "./stock-journal.module.css";

export function StockIdentity({ ticker, reportAction }: { ticker: string; reportAction?: ReactNode }) {
  const price = useQuery({
    queryKey: ["stock-prices", ticker, "1y"],
    queryFn: () => api.stockPrices(ticker, "1y"),
    staleTime: 60_000,
  });
  const data = price.data;
  const day = data?.last_date;
  const status = price.isError ? "Kursabruf fehlgeschlagen"
    : price.isPending ? "Kurse werden geladen"
    : data?.last_close == null ? "Kurs fehlt"
    : data.data_status === "fresh" ? data.session_phase === "intraday" ? "Laufende Sitzung" : "Aktuell bestätigt"
    : data.data_status === "stale" ? "Kursstand veraltet"
    : data.data_status === "partial" ? "Kursdaten unvollständig"
    : "Kursstand prüfen";
  return (
    <section aria-label="Unternehmen und Kursstand" className={`${journal.journal} ${styles.identity}`}>
      <div className={styles.identityTop}>
        <Link className={styles.backLink} href="/stocks"><ArrowLeft size={15} aria-hidden="true" /> Alle Aktien</Link>
        <a className={styles.actionJump} href="#aktien-aktionen">Aktionen <ArrowDown size={15} aria-hidden="true"/></a>
        {reportAction}
      </div>
      <div className={styles.identityFacts}>
        <div>
          <p className={journal.eyebrow}>Aktienanalyse</p>
          <h1 className={styles.title}><span className="inline-flex items-center gap-2"><Badge ticker={ticker}/>{ticker}</span></h1>
          {data?.name && data.name !== ticker && <p className={journal.muted}>{data.name}</p>}
        </div>
        <div className={styles.quote}>
          <p className={journal.mono}>
            {formatMoney(data?.last_close, data?.currency || "USD")}
          </p>
          <span className={journal.muted}>{day ? <>Kursstand <time dateTime={day}>{day.split("-").reverse().join(".")}</time></> : "Tageskurs"}</span>
          <StatusChip tone={price.isError ? "warning" : data?.data_status === "fresh" ? data.session_phase === "intraday" ? "neutral" : "good" : price.isPending ? "neutral" : "warning"}>{status}</StatusChip>
        </div>
      </div>
      {data && (
        <details className={styles.sources}>
          <summary className="cursor-pointer">Datenstand & Quelle</summary>
          <p className="mt-2">
            Kursbeobachtung {day ?? "nicht verfügbar"} · erwartete
            Börsensitzung {data.expected_as_of || "nicht bekannt"}
          </p>
          <p className="mt-1">
            Gespeichert / abgerufen {formatDateTime(data.cache_updated_at)} ·
            Quelle{" "}
            {data.source === "database" ? "Kursdatenbank" : "nicht verfügbar"}
          </p>
        </details>
      )}
    </section>
  );
}
