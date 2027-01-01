"use client";

import { Badge } from "@/components/studio/badge";
import { useBetaMode } from "@/components/beta-mode-provider";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Database, Search, XCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useId, useRef, useState } from "react";
import { api } from "@/lib/api/client";
import { qualityLabel } from "@/lib/format";

export function HeaderTools({ compact = false, showSearch = true }: { compact?: boolean; showSearch?: boolean }) {
  const beta = useBetaMode();
  if (!showSearch && beta) return null;
  return (
    <div className={compact ? `header-tools-compact flex min-w-0 items-center gap-2${showSearch ? " flex-1" : ""}` : "flex w-full flex-col gap-2 sm:flex-row xl:w-auto"}>
      {showSearch && <GlobalStockSearch />}
      {!beta && <DataQualityLink compact={compact} />}
    </div>
  );
}

function lookup(query: string) {
  return {
    queryKey: ["global-stock-search", query],
    queryFn: () => api.stockSearch(query),
    retry: false,
    staleTime: 300_000,
  };
}

export function GlobalStockSearch({ label = "Aktie global suchen", onPick, disabled }: {
  label?: string;
  onPick?: (ticker: string) => void;
  disabled?: boolean;
}) {
  const router = useRouter();
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const request = useRef(0);
  const [value, setValue] = useState("");
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const term = value.trim();

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(term), 180);
    return () => window.clearTimeout(timer);
  }, [term]);
  useEffect(() => {
    if (onPick) return;
    function shortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k" &&
          !document.querySelector("dialog[open]") && !event.defaultPrevented) {
        event.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [onPick]);

  const results = useQuery({ ...lookup(query), enabled: expanded && !!query && query === term });
  const rows = expanded && term && query === term ? results.data?.rows ?? [] : [];
  const selected = rows[active];
  useEffect(() => {
    if (selected) document.getElementById(listId + "-" + active)?.scrollIntoView({ block: "nearest" });
  }, [active, listId, selected]);

  function close() {
    request.current++;
    setExpanded(false);
    setActive(-1);
  }
  function choose(ticker: string) {
    close();
    setValue("");
    setQuery("");
    if (onPick) onPick(ticker);
    else {
      input.current?.blur();
      router.push("/stocks/" + encodeURIComponent(ticker.toUpperCase()));
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!term || disabled) return;
    if (selected) return choose(selected.ticker);
    const id = ++request.current;
    setExpanded(true);
    setQuery(term);
    const matches = await client.fetchQuery(lookup(term)).catch(() => undefined);
    if (id !== request.current || !input.current) return;
    const direct = term.toUpperCase();
    const exact = matches?.rows.find(row => row.ticker.toUpperCase() === direct);
    const name = matches?.rows.find(row => row.name?.toUpperCase().includes(direct));
    const directTicker = /^[A-Z0-9][A-Z0-9.^=-]{0,15}$/.test(term);
    const match = exact ?? name ?? (directTicker && !onPick ? undefined : matches?.rows[0]);
    if (match) choose(match.ticker);
    else if (!onPick && directTicker) choose(direct);
  }

  return <form className="relative min-w-0 sm:w-[310px]" onSubmit={submit}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) close(); }}>
    <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 z-10 size-4 -translate-y-1/2 text-[#687386]" />
    <input ref={input} disabled={disabled} aria-label={label} role="combobox" aria-autocomplete="list"
      aria-expanded={rows.length > 0} aria-controls={rows.length ? listId : undefined}
      aria-activedescendant={selected ? listId + "-" + active : undefined}
      aria-keyshortcuts={onPick ? undefined : "Meta+k Control+k"}
      className="h-10 w-full rounded-[10px] border border-[#d8e1ea] bg-white pl-9 pr-3 text-sm text-[#172033] outline-none focus:border-[#0f766e]"
      placeholder="Ticker oder Unternehmen" autoComplete="off" spellCheck={false} enterKeyHint="search"
      value={value}
      onChange={event => { request.current++; setValue(event.target.value); setActive(-1); setExpanded(true); }}
      onFocus={() => setExpanded(true)} onClick={() => setExpanded(true)}
      onKeyDown={event => {
        if (event.key === "Escape") { event.preventDefault(); close(); }
        const down = event.key === "ArrowDown";
        if (down || event.key === "ArrowUp") {
          event.preventDefault();
          setExpanded(true);
          if (rows.length) setActive(i => i < 0 ? (down ? 0 : rows.length - 1) : (i + (down ? 1 : -1) + rows.length) % rows.length);
        }
      }}
    />
    {!onPick && !value && <kbd className="pointer-events-none absolute right-3 top-1/2 hidden -translate-y-1/2 rounded border border-[var(--border)] px-1.5 py-0.5 text-xs text-[var(--muted)] lg:block">⌘ K</kbd>}
    {rows.length > 0 ? <div id={listId} role="listbox" aria-label="Suchergebnisse"
      className="absolute inset-x-0 top-full z-30 mt-1 max-h-[45dvh] overflow-y-auto rounded-xl border border-[var(--border)] bg-white p-1 shadow-xl">
      {rows.map((row, i) => <button key={row.ticker} id={listId + "-" + i} type="button" role="option"
        aria-selected={active === i} tabIndex={-1}
        className="flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left hover:bg-[var(--panel-soft)] aria-selected:bg-[var(--panel-strong)]"
        onMouseDown={event => event.preventDefault()} onClick={() => choose(row.ticker)}>
        <Badge ticker={row.ticker} />
        <span className="min-w-0 flex-1"><b>{row.ticker}</b><span className="block truncate text-xs text-[var(--muted)]">{row.name}</span></span>
        <span className="max-w-[35%] truncate text-xs text-[var(--muted)]">{row.exchange}</span>
      </button>)}
    </div> : expanded && term && <p role="status" className="absolute top-full z-30 mt-1 w-full rounded-lg border border-[var(--border)] bg-white p-3 text-xs shadow-lg">
      {query !== term || results.isFetching ? "Suche läuft …" : results.isError ? "Suche derzeit nicht verfügbar." : "Keine Treffer. Prüfe den Namen oder das Kürzel."}
    </p>}
  </form>;
}

function DataQualityLink({ compact }: { compact: boolean }) {
  const diagnostics = useQuery({
    queryKey: ["data-quality-header"],
    queryFn: api.dataQualitySummary,
    staleTime: 60_000,
    refetchInterval: 60_000
  });
  const status = diagnostics.isError ? "blocked" : diagnostics.data?.decision_status;
  const Icon = status === "trusted" ? CheckCircle2 : status === "blocked" ? XCircle : AlertTriangle;
  const tone = status === "trusted"
    ? "border-[#b7e2cf] bg-[#eaf7ef] text-[#138a57]"
    : status === "blocked"
      ? "border-[#f0b9b5] bg-[#fff0ef] text-[#c2413b]"
      : "border-[#efd58f] bg-[#fff7df] text-[#9a650f]";
  return (
    <Link
      className={`inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-[10px] border px-3 text-sm font-semibold transition hover:brightness-[0.98] ${tone}`}
      aria-label={compact ? `Datenqualität: ${status ? qualityLabel(status) : "Status wird geprüft"}` : undefined}
      href="/jobs#data-quality"
      title={diagnostics.isError ? "Aktueller Systemstatus konnte nicht geladen werden." : diagnostics.data?.summary ?? "Datenqualität wird geprüft"}
    >
      {diagnostics.isLoading ? <Database className="size-4 animate-pulse" /> : <Icon className="size-4" />}
      {compact ? <span className="hidden sm:inline">Datenqualität</span> : diagnostics.isLoading ? "Daten prüfen" : diagnostics.isError ? "Status nicht verfügbar" : status === "trusted" ? "OK" : status ? qualityLabel(status) : "Status unbekannt"}
    </Link>
  );
}
