"use client";

import styles from "./home-journal.module.css";
import { freshnessStatusLabel } from "@/lib/freshness-label";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, BookmarkPlus, ChevronDown, Clock3, Plus, ShieldCheck, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import type { HomeDashboard, WorkspaceState } from "@/lib/types/api";
import { Empty, HomeStatus, Panel, shortDate, TextLink } from "./home-ui";
import { notificationDeliveryLabels } from "../settings/notification-preferences";

import { GlobalStockSearch } from "@/components/ui/header-tools";
import { WatchPrice } from "./overview";
import { useProductUi } from "@/components/ui/ui-mode-provider";
export function HomeWatchlist({ data }: { data: HomeDashboard }) {
  const queryClient = useQueryClient();
  const workspace = useQuery({ queryKey: ["workspace"], queryFn: api.workspace, staleTime: 30_000 });
  const [input, setInput] = useState("");
  const [confirm, setConfirm] = useState("");
  const [feedback, setFeedback] = useState("");
  const [expanded, setExpanded] = useState(false);
  const saved = async (state: WorkspaceState) => {
    queryClient.setQueryData(["workspace"], state);
    await queryClient.invalidateQueries({ queryKey: ["home-dashboard"] });
  };
  async function persist(action: (ticker: string) => Promise<WorkspaceState>, ticker: string) {
    const state = await action(ticker);
    if (state.source !== "database") throw new Error("Watchlist nicht gespeichert");
    return state;
  }
  const add = useMutation({ mutationFn: (ticker: string) => persist(api.addWorkspaceTicker, ticker), onSuccess: async (state, ticker) => { setInput(""); setFeedback(ticker + " zur Watchlist hinzugefügt."); await saved(state); } });
  const remove = useMutation({ mutationFn: (ticker: string) => persist(api.removeWorkspaceTicker, ticker), onSuccess: async (state, ticker) => { setConfirm(""); setFeedback(ticker + " entfernt."); await saved(state); } });
  const tickers = workspace.data?.source === "database" ? workspace.data.watchlist : data.watchlist.map((row) => row.ticker);
  const pending = add.isPending || remove.isPending;
  const canEdit = workspace.data?.source === "database";
  const product = useProductUi();
  const shown = expanded ? tickers : tickers.slice(0, 8);
  const recent = (workspace.data?.recent_tickers ?? []).filter((ticker) => !tickers.includes(ticker)).slice(0, 8);
  function addTicker() {
    const clean = input.trim().toUpperCase();
    if (/^[A-Z0-9][A-Z0-9.=_^-]{0,31}$/.test(clean) && !pending && canEdit && !tickers.includes(clean)) {
      setFeedback("");
      add.mutate(clean);
    }
  }
  return <Panel id="watchlist" chapter="06 · Beobachtung" icon={BookmarkPlus} title="Meine Watchlist" detail="Beobachtete Aktien verwalten und zuletzt geöffnete Analysen wiederfinden." action={<TextLink href="/workspace#watchlists">Alle Listen & Pläne · {tickers.length} Favoriten</TextLink>}>
    {product ? <div className={styles.picker}>
      {input ? <>
        <strong>{input}</strong>
        {tickers.includes(input) ? <span>Bereits auf der Watchlist</span> :
          <button type="button" className="app-button app-button-primary" disabled={pending || !canEdit} onClick={addTicker}><Plus size={16}/> Hinzufügen</button>}
        <button type="button" disabled={pending} onClick={() => setInput("")}>Abbrechen</button>
      </> : <GlobalStockSearch label="Aktie zur Watchlist hinzufügen" disabled={pending || !canEdit}
        onPick={ticker => { add.reset(); remove.reset(); setFeedback(""); setInput(ticker); }}/>}
      <span role="status">{feedback}</span>
    </div> : <form className={`mb-4 flex max-w-md gap-2 ${styles.watchForm}`} onSubmit={(event) => { event.preventDefault(); addTicker(); }}>
      <label htmlFor="watchlist-ticker" className="sr-only">Ticker zur Watchlist hinzufügen</label>
      <input id="watchlist-ticker" className="h-10 min-w-0 flex-1 rounded-lg border border-[#d8e1ea] bg-white px-3 text-sm uppercase outline-none focus:border-[#0f766e]" placeholder="Ticker hinzufügen, z. B. AAPL" maxLength={32} value={input} onChange={(event) => setInput(event.target.value)} />
      <button type="submit" disabled={pending || !/^[A-Z0-9][A-Z0-9.=_^-]{0,31}$/i.test(input.trim()) || tickers.includes(input.trim().toUpperCase()) || !canEdit} className="inline-flex items-center gap-1.5 rounded-lg bg-[#0f766e] px-3 text-xs font-semibold text-[var(--text)] disabled:cursor-not-allowed disabled:opacity-50"><Plus size={14} />Hinzufügen</button>
    </form>}
    {(add.isError || remove.isError) && <p role="alert" className="mb-3 text-sm text-[var(--home-bad,#c2413b)]">Die Watchlist konnte nicht gespeichert werden. Bitte erneut versuchen.</p>}
    {(workspace.isError || workspace.data?.source === "default") && <p role="alert" className="mb-3 text-xs text-[var(--home-warning,#b7791f)]">Die Watchlist-Verwaltung ist derzeit nicht verfügbar. Der letzte gespeicherte Überblick bleibt sichtbar.</p>}
    {!tickers.length ? <Empty text="Noch keine Favoriten. Suche eine Aktie und bestätige mit „Hinzufügen“." /> : <div className={`grid gap-x-5 gap-y-2 md:grid-cols-2 xl:grid-cols-4 ${styles.watchGrid}`}>{shown.map((ticker,i) => {
      const row = data.watchlist.find((item) => item.ticker === ticker);
      return <div key={ticker} className="flex items-center gap-1 rounded-lg border border-[var(--home-rule,#e3e8ef)] bg-[#fbfcfd]">
        <Link href={`/stocks/${encodeURIComponent(ticker)}`} className="min-w-0 flex-1 px-3 py-2.5"><b className="text-sm text-[var(--home-ink,#172033)]">{ticker}</b>{product && i<8 && <WatchPrice ticker={ticker}/>}<p className="mt-1 truncate text-[11px] text-[var(--home-muted,#687386)]">{row?.data_status === "available" ? `Score ${row.overall_score} · RS ${row.rs_rating ?? "–"} · ${row.top_warning || "Keine Warnung"}` : row?.data_status === "error" ? "Bewertung derzeit nicht verfügbar" : row ? "Noch nicht bewertet" : "Bewertung öffnen"}</p>{row?.data_status === "available" && <p className="mt-1 text-[10px] text-[var(--home-muted,#687386)]">Stand {shortDate(row.as_of)}{row.overall_status === "limited" ? " · eingeschränkt" : row.as_of && data.market.session?.last_completed_as_of && row.as_of < data.market.session.last_completed_as_of ? " · veraltet" : ""}</p>}</Link>
        {confirm === ticker ? <div className={styles.confirm}>
          <button disabled={pending} type="button" onClick={() => remove.mutate(ticker)}>{ticker} entfernen</button>
          <button disabled={pending} type="button" onClick={() => setConfirm("")}>Abbrechen</button>
        </div> : <button aria-label={`${ticker} aus Watchlist entfernen`} disabled={pending || !canEdit} className="mr-1 rounded-md p-2 text-[var(--home-muted,#94a3b8)] hover:bg-[#fbeeee] hover:text-[var(--home-bad,#c2413b)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#0f766e] disabled:opacity-40" type="button" onClick={() => { setFeedback(""); setConfirm(ticker); }}><Trash2 size={16} /></button>}
      </div>;
    })}</div>}
    {tickers.length > 8 && <button type="button" className={`mt-3 text-xs font-semibold text-[var(--home-brand,#0f766e)] ${styles.textButton}`} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? "Weniger anzeigen" : `Alle ${tickers.length} Aktien anzeigen`}</button>}
    {!!recent.length && <div className={`mt-5 flex flex-wrap items-center gap-2 border-t border-[var(--home-rule,#e3e8ef)] pt-4 ${styles.recent}`}><span className="mr-1 inline-flex items-center gap-1.5 text-xs text-[var(--home-muted,#687386)]"><Clock3 size={13} />Zuletzt geöffnet</span>{recent.map((ticker) => <Link key={ticker} href={`/stocks/${encodeURIComponent(ticker)}`} className="rounded-md bg-[#edf2f6] px-2.5 py-1 text-xs font-medium text-[var(--home-muted,#475569)] hover:text-[var(--home-brand,#0f766e)]">{ticker}</Link>)}</div>}
  </Panel>;
}

export function HomeSystemStatus({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const quality = useQuery({ queryKey: ["data-diagnostics"], queryFn: api.dataDiagnostics, staleTime: 60_000, enabled: open });
  const notifications = useQuery({ queryKey: ["pushover-delivery-log"], queryFn: api.pushoverDeliveryLog, staleTime: 30_000, enabled: open });
  return <details id="systemstatus" open={open} onToggle={(event) => onOpenChange(event.currentTarget.open)} className={`dashboard-section scroll-mt-28 ${styles.panel} ${styles.disclosure}`}>
    <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-md text-sm font-semibold text-[var(--home-muted,#475569)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#0f766e]"><span><span className={styles.chapter}>07 · System</span><span className={styles.disclosureTitle}>Daten & Meldungen</span></span><ChevronDown size={16} className="shrink-0" aria-hidden="true" /></summary>
    <div className={styles.panelBody}>
    <p className="mt-2 text-xs text-[var(--home-muted,#687386)]">Datenaktualität, Kapitalmaßnahmen und der Versandstatus deiner Benachrichtigungen.</p>
    <div className="mt-5 grid gap-6 lg:grid-cols-3">
      <div><h3 className={`mb-3 flex items-center gap-1.5 text-xs font-semibold text-[var(--home-muted,#475569)] ${styles.subheading}`}><Clock3 size={14} />Datenaktualität</h3>
        {quality.isLoading ? <Empty text="Datenstatus wird geladen …" /> : quality.isError ? <Empty text="Datenstatus derzeit nicht verfügbar." /> : <div className={`space-y-2 ${styles.rowList}`}>{quality.data?.freshness.map((item) => <div key={item.name} className="flex items-center justify-between gap-3 rounded-lg bg-[#f7f9fb] px-3 py-2"><div><p className="text-xs font-medium text-[var(--home-muted,#475569)]">{freshnessLabel(item.name)}</p><p className="mt-0.5 text-[11px] text-[var(--home-muted,#94a3b8)]">{item.metadata?.not_applicable ? "Keine zu prüfenden Aktien" : item.as_of || "Stand fehlt"}</p>{(["relative_strength", "institutional_13f", "fundamentals_tracked"].includes(item.name)) && item.detail && <p className="mt-1 text-[11px] leading-4 text-[var(--home-muted,#687386)]">{item.detail}</p>}</div><HomeStatus tone={item.metadata?.not_applicable ? "neutral" : item.status === "fresh" ? "good" : item.status === "stale" ? "warning" : "bad"}>{freshnessStatusLabel(item)}</HomeStatus></div>)}</div>}
        <div className="mt-3"><TextLink href="/jobs#data-quality">Datenqualität öffnen</TextLink></div>
      </div>
      <div><h3 className={`mb-3 flex items-center gap-1.5 text-xs font-semibold text-[var(--home-muted,#475569)] ${styles.subheading}`}><ShieldCheck size={14} />Kapitalmaßnahmen</h3>
        {quality.isLoading ? <Empty text="Kapitalmaßnahmen werden geladen …" /> : quality.isError ? <Empty text="Kapitalmaßnahmen derzeit nicht verfügbar." /> : !quality.data?.corporate_events.length ? <Empty text="Keine auffälligen Split- oder Dividendenkandidaten." /> : <div className={`space-y-2 ${styles.rowList}`}>{quality.data.corporate_events.slice(0, 5).map((item, i) => <Link key={`${item.ticker}-${i}`} href={`/stocks/${encodeURIComponent(item.ticker)}`} className="block rounded-lg bg-[#f7f9fb] px-3 py-2"><div className="flex flex-wrap items-center justify-between gap-2"><b className="text-xs text-[var(--home-ink,#172033)]">{item.ticker}</b><HomeStatus tone={item.severity === "critical" ? "bad" : item.severity === "warning" ? "warning" : "neutral"}>{item.label}</HomeStatus></div><p className="mt-1 text-[11px] text-[var(--home-muted,#687386)]">{item.event_date || item.detail}</p></Link>)}</div>}
      </div>
      <div><h3 className={`mb-3 flex items-center gap-1.5 text-xs font-semibold text-[var(--home-muted,#475569)] ${styles.subheading}`}><BellRing size={14} />Letzte Benachrichtigungen</h3>
        {notifications.isLoading ? <Empty text="Meldungen werden geladen …" /> : notifications.isError ? <Empty text="Zustellstatus derzeit nicht verfügbar." /> : !notifications.data?.entries.length ? <Empty text="Noch keine Benachrichtigungen protokolliert." /> : <div className={`space-y-2 ${styles.rowList}`}>{notifications.data.entries.slice(0, 5).map((item, i) => <Link key={`${item.timestamp}-${i}`} href={item.ticker ? `/sell-monitor/${encodeURIComponent(item.ticker)}` : "/settings"} className="block rounded-lg bg-[#f7f9fb] px-3 py-2"><div className="flex items-center justify-between gap-2"><b className="text-xs text-[var(--home-ink,#172033)]">{item.ticker || "System"}</b><HomeStatus tone={item.status === "sent" ? "good" : item.status === "failed" ? "bad" : "neutral"}>{notificationDeliveryLabels[item.status]}</HomeStatus></div><p className="mt-1 text-[11px] text-[var(--home-muted,#687386)]">{formatDateTime(item.timestamp)}</p><p className="mt-1 text-[11px] text-[var(--home-muted,#687386)]">{item.detail}</p></Link>)}</div>}
        <div className="mt-3"><TextLink href="/settings#notifications">Benachrichtigungen einstellen & Protokoll öffnen</TextLink></div>
      </div>
    </div>
    </div>
  </details>;
}
function freshnessLabel(name: string) {
  return ({ prices: "Kurse", market_snapshot: "Marktstatus", trend_benchmark: "Trend-Benchmark", market_breadth: "Marktbreite", relative_strength: "Relative Stärke", fundamentals_tracked: "Fundamentaldaten · Persönlicher Prüfumfang", earnings_calendar: "Earnings-Kalender", institutional_13f: "13F-Daten", sell_ranking: "Verkaufsmonitor" } as Record<string, string>)[name] ?? name;
}
