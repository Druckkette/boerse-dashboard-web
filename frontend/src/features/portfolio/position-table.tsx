"use client";
import { Badge } from "@/components/studio/badge";
import { storageKey } from "@/lib/member-storage";
import { Explanation, GlossaryLabel } from "@/components/ui/explanation";
import { findExplanation } from "@/lib/glossary/index";


import { useStudio, useProductUi, useUiDraft } from "@/components/ui/ui-mode-provider";
import {
  ColumnDef,
  VisibilityState,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable
} from "@tanstack/react-table";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ArrowUpDown, Check, ChevronDown, Columns3, ExternalLink, Search, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { StatusChip } from "@/components/ui/status-chip";
import { api } from "@/lib/api/client";
import { positiveDecimalInput } from "@/lib/number-input";
import { formatMoney, formatNumber, formatPercent, portfolioStatusLabel } from "@/lib/format";
import type { PortfolioAfterHoursPosition, PortfolioPosition, Tone } from "@/lib/types/api";
import type { CalendarEvent } from "@/lib/desk";
import { StopDistance } from "./stop-distance";
import { matchesPositionFilter, shortDepotDate, unitPrice, type PositionFilter } from "./depot-review";
import journal from "@/features/market/market-journal.module.css";
import styles from "./portfolio-journal.module.css";

const SORT_KEY = "portfolio-position-sorting-v1";
const VISIBILITY_KEY = "portfolio-position-columns-v1";
const filters: { value: PositionFilter; label: string }[] = [
  { value: "all", label: "Alle" }, { value: "stop-hit", label: "Stopp erreicht" }, { value: "missing-stop", label: "Ohne Stopp" }, { value: "review", label: "Status prüfen" },
  { value: "quotes", label: "Kurse prüfen" }, { value: "earnings", label: "Quartalszahlen" },
];
const noEarnings = new Map<string, CalendarEvent>();
const mobileSorts = [
  { value: "market_value:desc", label: "Größter Wert" },
  { value: "daily_pnl_abs:asc", label: "Tagesverlust zuerst" },
  { value: "pnl_pct:desc", label: "Offenes Ergebnis" },
  { value: "ticker:asc", label: "Ticker A–Z" },
];
const statusTone: Record<PortfolioPosition["status"], Tone> = {
  ok: "good",
  watch: "warning",
  risk: "warning",
  sell: "bad"
};

export function PositionTable({
  positions,
  afterHoursByTicker,
  earnings = noEarnings,
  filter = "all",
  onFilterChange,
  search = "",
  onSearchChange,
}: {
  positions: PortfolioPosition[];
  afterHoursByTicker?: Map<string, PortfolioAfterHoursPosition>;
  earnings?: ReadonlyMap<string, CalendarEvent>;
  filter?: PositionFilter;
  onFilterChange?: (value: PositionFilter) => void;
  search?: string;
  onSearchChange?: (value: string) => void;
}) {
  const product = useProductUi();
  const tableId = useStudio() ? "positionsdetails" : "positionen";
  const router = useRouter();
  const [sorting, setSorting] = useState<SortingState>([{ id: "market_value", desc: true }]);
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>({});
  const showAfterHours = Boolean(afterHoursByTicker?.size);
  const counts = useMemo(() => Object.fromEntries(filters.map(({ value }) => [value, positions.filter(position => matchesPositionFilter(position, value, earnings)).length])), [positions, earnings]);
  const visiblePositions = useMemo(() => {
    if (!product) return positions;
    const needle = search.trim().toLocaleLowerCase("de-DE");
    return positions.filter(position =>
      matchesPositionFilter(position, filter, earnings) &&
      (!needle || `${position.ticker} ${position.name}`.toLocaleLowerCase("de-DE").includes(needle))
    );
  }, [earnings, filter, positions, product, search]);

  useEffect(() => {
    setSorting(readStoredState<SortingState>(SORT_KEY, [{ id: "market_value", desc: true }]));
    setColumnVisibility(readStoredState<VisibilityState>(product ? `${VISIBILITY_KEY}-product` : VISIBILITY_KEY, product ? { atr_pct: false, beta_balancer_score: false, risk_contribution: false, position_loss_risk: false, pnl_abs: false, weight_pct: false } : {}));
  }, [product]);
  useEffect(() => { window.localStorage.setItem(storageKey(SORT_KEY), JSON.stringify(sorting)); }, [sorting]);
  useEffect(() => { window.localStorage.setItem(storageKey(product ? `${VISIBILITY_KEY}-product` : VISIBILITY_KEY), JSON.stringify(columnVisibility)); }, [columnVisibility, product]);

  const columns = useMemo<ColumnDef<PortfolioPosition>[]>(() => [
    {
      accessorKey: "ticker",
      header: "Position",
      enableHiding: false,
      cell: ({ row }) => <div><Link className={product ? styles.ticker : "font-semibold text-[#172033]"} href={`/sell-monitor/${encodeURIComponent(row.original.ticker)}`} onClick={event => event.stopPropagation()}><span className="inline-flex items-center gap-2"><Badge ticker={row.original.ticker}/>{row.original.ticker}</span></Link><div className="max-w-40 truncate text-xs text-[#687386]">{row.original.name}</div>{product && <><QuoteStamp position={row.original} /><EarningsStamp event={earnings.get(row.original.ticker)} /></>}</div>
    },
    { id: "market_value", accessorFn: row => product && row.base_currency && row.base_currency !== row.currency ? row.base_market_value ?? undefined : row.market_value, sortUndefined: "last", header: "Positionswert", cell: ({ row }) => <PositionValue position={row.original} showBase={product} /> },
    ...(showAfterHours ? [{
      id: "after_hours",
      header: "After Market",
      cell: ({ row }: { row: { original: PortfolioPosition } }) => <AfterHoursCell quote={afterHoursByTicker?.get(row.original.ticker)} />
    } satisfies ColumnDef<PortfolioPosition>] : []),
    { accessorKey: "pnl_pct", header: "P&L %", cell: ({ getValue }) => <SignedValue value={Number(getValue())} suffix="%" /> },
    { accessorKey: "pnl_abs", header: "P&L", cell: ({ row, getValue }) => <SignedValue value={Number(getValue())} suffix={` ${row.original.currency}`} digits={0} /> },
    { id: "daily_pnl_abs", accessorFn: row => (product ? row.daily_pnl_pct : row.daily_pnl_abs) ?? undefined, sortUndefined: "last", header: "G/V Vortag", cell: ({ row }) => <DailyChangeCell position={row.original} showDate={product} /> },
    { accessorKey: "weight_pct", header: "Gewicht", cell: ({ getValue }) => formatPercent(Number(getValue()), 1, false) },
    { accessorKey: "atr_pct", header: "ATR", cell: ({ getValue }) => typeof getValue() === "number" ? formatPercent(Number(getValue()), 1, false) : "–" },
    { accessorKey: "beta_balancer_score", header: "Beta-Balancer", cell: ({ getValue }) => formatNumber(getValue() as number | null) },
    { accessorKey: "risk_contribution", header: "Risikobeitrag", cell: ({ getValue }) => formatNumber(getValue() as number | null) },
    { id: "current_price", accessorFn: row => unitPrice(row) ?? undefined, sortUndefined: "last", header: "Stückpreis", cell: ({ row }) => <UnitPrice position={row.original} /> },
    { accessorKey: "stop_price", header: "Stopp", cell: StopPriceColumn },
    { accessorKey: "position_loss_risk", header: "Verlustrisiko", cell: ({ row, getValue }) => typeof getValue() === "number" ? formatMoney(Number(getValue()), row.original.currency, 0) : "–" },
    {
      accessorKey: "status",
      header: "Status",
      cell: ({ row }) => {
        const implausible = row.original.entry_price <= 0 || row.original.current_price <= 0;
        return <StatusChip tone={implausible ? "bad" : statusTone[row.original.status]}>{implausible ? "Daten prüfen" : portfolioStatusLabel(row.original.status)}</StatusChip>;
      }
    }
  ], [afterHoursByTicker, earnings, product, showAfterHours]);

  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: visiblePositions,
    columns,
    getRowId: (row, index) => row.position_id || row.ticker || String(index),
    state: { sorting, columnVisibility },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setColumnVisibility,
    getSortedRowModel: getSortedRowModel(),
    getCoreRowModel: getCoreRowModel()
  });
  const rows = table.getRowModel().rows;
  const scrollParentRef = useRef<HTMLDivElement>(null);
  const rowVirtualizer = useVirtualizer({ count: rows.length, getScrollElement: () => scrollParentRef.current, estimateSize: () => product ? 74 : 58, overscan: 10 });
  const virtualRows = rowVirtualizer.getVirtualItems();
  const totalSize = rowVirtualizer.getTotalSize();
  const paddingTop = virtualRows.length ? virtualRows[0].start : 0;
  const paddingBottom = virtualRows.length ? totalSize - virtualRows[virtualRows.length - 1].end : 0;

  if (!positions.length) return <section id={tableId} className={product ? `${journal.journal} ${styles.chapter}` : undefined}><EmptyPortfolio /></section>;
  const activeSort = `${sorting[0]?.id || "market_value"}:${sorting[0]?.desc ? "desc" : "asc"}`;

  return (
    <section id={tableId} className={product ? `${journal.journal} ${styles.chapter}` : "overflow-hidden rounded-[14px] border border-[#e3e8ef] bg-white shadow-[0_5px_18px_rgba(15,23,42,0.05)]"}>
      <div className={product ? styles.header : "flex items-center justify-between gap-3 border-b border-[#e8edf2] px-4 py-3"}>
        <div>{product && <p className={journal.eyebrow}>01 · Bestand & Stopps</p>}<h2 className={product ? styles.title : "text-sm font-semibold text-[#172033]"}>Positionen</h2>{product ? <p className={journal.muted} aria-live="polite">{rows.length} von {positions.length} angezeigt</p> : <p className="mt-0.5 text-xs text-[#687386]">Sortierung und sichtbare Spalten werden in diesem Browser gespeichert.</p>}</div>
        <details className={product ? "relative hidden lg:block" : "relative"}>
          <summary className="inline-flex h-9 cursor-pointer list-none items-center gap-2 rounded-[9px] border border-[#d8e1ea] px-3 text-sm font-medium text-[#172033]"><Columns3 size={15} /> Spalten</summary>
          <div className="absolute right-0 z-20 mt-2 w-56 rounded-[10px] border border-[#d8e1ea] bg-white p-2 shadow-[0_14px_32px_rgba(15,23,42,0.14)]">
            {table.getAllLeafColumns().filter((column) => column.getCanHide()).map((column) => (
              <label key={column.id} className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-sm hover:bg-[#f5f8fa]">
                <input checked={column.getIsVisible()} type="checkbox" onChange={column.getToggleVisibilityHandler()} />
                {columnLabel(column.id)}
              </label>
            ))}
          </div>
        </details>
      </div>
      {product && <div className={styles.positionControls}>
        <div className={styles.filters} role="group" aria-label="Positionen filtern">
          {filters.filter(item => (item.value !== "quotes" && item.value !== "earnings" && item.value !== "stop-hit") || counts[item.value] || filter === item.value).map(item => <button key={item.value} type="button" aria-pressed={filter === item.value} onClick={() => onFilterChange?.(item.value)}>{item.label} <span className={journal.mono}>{counts[item.value]}</span></button>)}
        </div>
        <div className={styles.positionInputs}>
          <label className={styles.search}><Search size={16} aria-hidden="true" /><input type="search" aria-label="Position suchen" placeholder="Ticker / Name" value={search} onChange={event => onSearchChange?.(event.target.value)} /></label>
          <label className="min-w-0 lg:hidden"><span className="sr-only">Positionen sortieren</span><select className={styles.sort} value={mobileSorts.some(item => item.value === activeSort) ? activeSort : ""} onChange={event => { const [id, direction] = event.target.value.split(":"); setSorting([{ id, desc: direction === "desc" }]); }}>
            <option value="" disabled>Tabellensortierung</option>
            {mobileSorts.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select></label>
        </div>
      </div>}
      {product && !rows.length && <p className={styles.body}>Keine Position entspricht der Auswahl. <button type="button" className={styles.reviewLink} onClick={() => { onSearchChange?.(""); onFilterChange?.("all"); }}>Filter zurücksetzen</button></p>}
      <div className={product ? "lg:hidden" : "divide-y divide-[#e8edf2] md:hidden"}>
        {rows.map((row) => product
          ? <CompactPosition key={row.id} position={row.original} quote={afterHoursByTicker?.get(row.original.ticker)} earnings={earnings.get(row.original.ticker)} />
          : <MobilePositionCard key={row.id} position={row.original} quote={afterHoursByTicker?.get(row.original.ticker)} />)}
      </div>

      <div ref={scrollParentRef} className={product ? "hidden max-h-[580px] overflow-auto lg:block" : "hidden max-h-[520px] overflow-auto md:block"}>
        <table className={`w-full ${product ? "min-w-[780px]" : "min-w-[1320px]"} border-collapse text-sm`}>
          <thead className={product ? styles.tableHead : "sticky top-0 z-10 bg-[#f6f8fb] text-left text-[10px] uppercase tracking-[0.06em] text-[#687386]"}>
            {table.getHeaderGroups().map((group) => <tr key={group.id}>{group.headers.map((header) => (
              <th key={header.id} scope="col" aria-sort={header.column.getIsSorted() === "asc" ? "ascending" : header.column.getIsSorted() === "desc" ? "descending" : undefined} className="border-b border-[#e3e8ef] px-3 py-3 font-semibold">
                {header.isPlaceholder ? null : header.column.getCanSort() ? (
                  <button className="inline-flex items-center gap-1.5" type="button" onClick={header.column.getToggleSortingHandler()}>
                    {flexRender(header.column.columnDef.header, header.getContext())}<ArrowUpDown size={12} />
                  </button>
                ) : flexRender(header.column.columnDef.header, header.getContext())}
                {typeof header.column.columnDef.header === "string" && findExplanation(header.column.columnDef.header) && <Explanation label={header.column.columnDef.header} text={findExplanation(header.column.columnDef.header)!.description} iconOnly />}
              </th>
            ))}</tr>)}
          </thead>
          <tbody>
            {paddingTop > 0 ? <tr aria-hidden="true"><td colSpan={table.getVisibleLeafColumns().length} style={{ height: paddingTop }} /></tr> : null}
            {virtualRows.map((virtualRow) => {
              const row = rows[virtualRow.index];
              return <tr key={row.id} data-index={virtualRow.index} ref={product ? rowVirtualizer.measureElement : undefined} className={product ? styles.tableRow : "cursor-pointer border-b border-[#eef2f6] transition hover:bg-[#f6faf9]"} onClick={() => router.push(`/sell-monitor/${encodeURIComponent(row.original.ticker)}`)}>
                {row.getVisibleCells().map((cell) => <td key={cell.id} className="px-3 py-3">{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>)}
              </tr>;
            })}
            {paddingBottom > 0 ? <tr aria-hidden="true"><td colSpan={table.getVisibleLeafColumns().length} style={{ height: paddingBottom }} /></tr> : null}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function UnitPrice({ position }: { position: PortfolioPosition }) {
  const price = unitPrice(position);
  return price == null ? "–" : formatMoney(price, position.currency);
}

function PositionValue({ position, showBase }: { position: PortfolioPosition; showBase: boolean }) {
  const base = showBase && position.base_currency && position.base_currency !== position.currency && position.base_market_value != null;
  return <><span>{formatMoney(position.market_value, position.currency, 0)}</span>{base && <span className={styles.baseValue}>{formatMoney(position.base_market_value, position.base_currency, 0)}</span>}</>;
}

function CompactPosition({ position, quote, earnings }: { position: PortfolioPosition; quote?: PortfolioAfterHoursPosition; earnings?: CalendarEvent }) {
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const id = useId();
  const implausible = position.entry_price <= 0 || position.current_price <= 0;
  return <article className={styles.compactPosition}>
    <div className={styles.compactLine}>
      <Link href={`/sell-monitor/${encodeURIComponent(position.ticker)}`} className={styles.ticker}><span className="inline-flex items-center gap-2"><Badge ticker={position.ticker}/>{position.ticker}</span></Link>
      <button type="button" className={styles.expandPosition} aria-label={`${position.ticker} Positionsdetails`} aria-describedby={`${id}-summary`} aria-expanded={open} aria-controls={id} onClick={() => { setLoaded(true); setOpen(!open); }}>
        <span id={`${id}-summary`} className={styles.compactNumbers}><span><span className="sr-only">Positionswert </span>{formatMoney(position.market_value, position.currency, 0)}</span><span><span className="sr-only">Tagesergebnis </span>{position.daily_pnl_pct == null ? "–" : <SignedValue value={position.daily_pnl_pct} suffix="%" digits={2} />}</span></span>
        <StatusChip tone={implausible ? "bad" : statusTone[position.status]}>{implausible ? "Daten prüfen" : portfolioStatusLabel(position.status)}</StatusChip>
        <ChevronDown size={15} aria-hidden="true" />
      </button>
    </div>
    <div className={styles.positionStamps}><QuoteStamp position={position} warningOnly /><EarningsStamp event={earnings} /></div>
    <div id={id} hidden={!open} className={styles.expandedPosition}>
      {loaded && <>
        <p className={journal.muted}>{position.name}</p>
        <dl className={styles.positionFacts}>
          <div><dt>Gewichtung</dt><dd>{formatPercent(position.weight_pct, 1, false)}</dd></div>
          <div><dt>Einstand je Stück</dt><dd>{formatMoney(position.entry_price, position.currency)}</dd></div>
          <div><dt>Seit Vortagsschluss</dt><dd><DailyChangeCell position={position} showDate /></dd></div>
          <div><dt>Offenes Ergebnis</dt><dd>{formatPercent(position.pnl_pct)}</dd></div>
          {quote?.available && <div><dt>After Market</dt><dd><AfterHoursCell quote={quote} /></dd></div>}
        </dl>
        <div className={styles.positionStop}>
          <div><span>Stückpreis</span><div><UnitPrice position={position} /></div><QuoteStamp position={position} /></div>
          <div><span>Stopp {position.currency} bearbeiten</span><StopPriceCell key={`${position.ticker}-${position.stop_price ?? "none"}`} mobile position={position} /></div>
        </div>
      </>}
    </div>
  </article>;
}

function QuoteStamp({ position, warningOnly = false }: { position: PortfolioPosition; warningOnly?: boolean }) {
  const day = position.quote_as_of ?? position.price_as_of;
  if (position.quote_status === "stale") return <span className={styles.quoteWarning}>Kurs älter · {shortDepotDate(day)}</span>;
  if (position.quote_status === "missing") return <span className={styles.quoteWarning}>Marktkurs fehlt</span>;
  return day && !warningOnly ? <span className={styles.quoteStamp}>Kursstand {shortDepotDate(day)}</span> : null;
}

function EarningsStamp({ event }: { event?: CalendarEvent }) {
  return event ? <span className={styles.quoteStamp}>Quartalszahlen {shortDepotDate(event.date)}{event.date_conflict ? " · Termin prüfen" : ""}</span> : null;
}

function MobilePositionCard({ position, quote }: { position: PortfolioPosition; quote?: PortfolioAfterHoursPosition }) {
  const implausible = position.entry_price <= 0 || position.current_price <= 0;
  return <div className="p-4">
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0"><Link className="inline-flex items-center gap-1.5 font-semibold text-[#172033]" href={`/sell-monitor/${encodeURIComponent(position.ticker)}`}><Badge ticker={position.ticker}/>{position.ticker}<ExternalLink size={13} aria-hidden="true" /></Link><div className="mt-0.5 break-words text-xs text-[#687386]">{position.name}</div></div>
      <StatusChip tone={implausible ? "bad" : statusTone[position.status]}>{implausible ? "Daten prüfen" : portfolioStatusLabel(position.status)}</StatusChip>
    </div>
    <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
      <MobileMetric label="Positionswert" value={<PositionValue position={position} showBase={false} />} />
      <MobileMetric label="P&L" value={formatPercent(position.pnl_pct)} tone={position.pnl_pct >= 0 ? "good" : "bad"} />
      <MobileMetric label="Stückpreis" value={<UnitPrice position={position} />} />
      <div className="rounded-[8px] bg-[#f7f9fb] px-2.5 py-2">
        <div className="text-[10px] uppercase text-[#687386]">Stopp {position.currency} bearbeiten</div>
        <StopPriceCell
          key={`${position.ticker}-${position.stop_price ?? "none"}-mobile`}
          mobile
          position={position}
        />
      </div>
      <div className="rounded-[8px] bg-[#f7f9fb] px-2.5 py-2"><div className="text-[10px] uppercase text-[#687386]">G/V zum Vortagsschluss</div><DailyChangeCell position={position} /></div>
      {quote?.available ? <MobileMetric label="After Market" value={formatPercent(quote.after_hours_change_pct)} tone={(quote.after_hours_change_pct ?? 0) >= 0 ? "good" : "bad"} /> : null}
    </div>
  </div>;
}

function MobileMetric({ label, value, tone = "neutral" }: { label: string; value: React.ReactNode; tone?: Tone }) {
  const color = tone === "good" ? "text-[#138a57]" : tone === "bad" ? "text-[#c2413b]" : "text-[#172033]";
  return <div className="rounded-[8px] bg-[#f7f9fb] px-2.5 py-2"><div className="text-[10px] uppercase text-[#687386]"><GlossaryLabel text={label} /></div><div className={`mt-0.5 font-semibold ${color}`}>{value}</div></div>;
}

function AfterHoursCell({ quote }: { quote?: PortfolioAfterHoursPosition }) {
  if (!quote) return <span className="text-[#8b95a5]">Nicht geladen</span>;
  if (!quote.available || typeof quote.after_hours_price !== "number") return <span className="text-[#8b95a5]">Nicht verfügbar</span>;
  const value = quote.after_hours_change_pct ?? 0;
  return <div className={value >= 0 ? "text-[#138a57]" : "text-[#c2413b]"}><div className="font-medium">{formatMoney(quote.after_hours_price, quote.currency)}</div><div className="text-xs">{formatPercent(value, 2)}</div></div>;
}

function DailyChangeCell({ position, showDate = false }: { position: PortfolioPosition; showDate?: boolean }) {
  if (typeof position.daily_pnl_abs !== "number" || typeof position.daily_pnl_pct !== "number") return <span className="text-[#8b95a5]">Nicht verfügbar</span>;
  return <div title={`Aktueller Kursstand: ${position.price_as_of}; Schlusskurs-Referenz: ${position.previous_close_date}`}>
    <SignedValue value={position.daily_pnl_abs} suffix={` ${position.currency}`} digits={2} />
    <div className="text-xs"><SignedValue value={position.daily_pnl_pct} suffix="%" digits={2} /></div>
    {showDate && position.previous_close_date && position.price_as_of && <div className={styles.quoteStamp}>{shortDepotDate(position.previous_close_date)} → {shortDepotDate(position.price_as_of)}</div>}
  </div>;
}

function SignedValue({ value, suffix, digits = 1 }: { value: number; suffix: string; digits?: number }) {
  return <span className={value >= 0 ? "font-medium text-[#138a57]" : "font-medium text-[#c2413b]"}>{value > 0 ? "+" : ""}{formatNumber(value, digits)}{suffix}</span>;
}

// Stable component identity keeps a draft through quote/after-hours updates.
function StopPriceColumn({ row }: { row: { original: PortfolioPosition } }) {
  return <StopPriceCell key={`${row.original.ticker}-${row.original.stop_price ?? "none"}`} position={row.original} />;
}

function StopPriceCell({ position, mobile = false }: { position: PortfolioPosition; mobile?: boolean }) {
  const product = useProductUi();
  const queryClient = useQueryClient();
  const [value, setValue] = useState(formatEditableNumber(position.stop_price));
  useUiDraft(value !== formatEditableNumber(position.stop_price));
  const mutation = useMutation({
    mutationFn: (stopPrice: number | null) => api.updatePortfolioStop(position.ticker, stopPrice, position.currency),
    onSuccess: () => invalidatePortfolioTable(queryClient)
  });
  function save() {
    const parsed = positiveDecimalInput(value);
    if (parsed.kind !== "value") return;
    const nextStop = parsed.value;
    const currentStop = typeof position.stop_price === "number" ? position.stop_price : null;
    if (numbersEqual(nextStop, currentStop) || mutation.isPending) return;
    mutation.mutate(nextStop);
  }
  const currentStop = typeof position.stop_price === "number" ? position.stop_price : null;
  const parsed = positiveDecimalInput(value);
  const isDirty = parsed.kind === "value" && !numbersEqual(parsed.value, currentStop);
  return <div className={`flex flex-wrap items-center gap-2 ${mobile ? "mt-1" : ""}`} onClick={(event) => event.stopPropagation()}>
    <input
      aria-label={`${position.ticker} Stopp ${position.currency}`}
      aria-invalid={parsed.kind === "invalid" || (parsed.kind === "empty" && currentStop !== null)}
      className={`${mobile ? `${product ? "h-11" : "h-9"} min-w-0 flex-1` : "h-8 w-24"} rounded-[7px] border border-[#d8e1ea] bg-white px-2 text-right text-sm tabular-nums text-[#172033] outline-none focus:border-[#0f766e]`}
      inputMode="decimal" placeholder="–" value={value} disabled={mutation.isPending}
      onBlur={product ? undefined : save} onChange={(event) => setValue(event.target.value)}
      onKeyDown={(event) => { if (event.key === "Enter") { if (product) save(); else event.currentTarget.blur(); } if (event.key === "Escape") { event.preventDefault(); setValue(formatEditableNumber(position.stop_price)); } }}
    />
    {mobile || product ? (
      <button
        aria-label={`${position.ticker} Stopp speichern`}
        className={`inline-flex ${mobile && product ? "h-11" : "h-9"} shrink-0 px-3 items-center justify-center rounded-[7px] bg-[#0f766e] text-white transition hover:bg-[#0b5f59] disabled:cursor-not-allowed disabled:opacity-40`}
        disabled={!isDirty || mutation.isPending}
        title="Stopp speichern"
        type="button"
        onClick={save}
      >
        {product ? "Speichern" : <Check size={16} />}
      </button>
    ) : null}
    {currentStop !== null && <button type="button" className={`${mobile && product ? "min-h-11" : ""} text-xs underline`} disabled={mutation.isPending} aria-label={`${position.ticker} Stopp entfernen`} onClick={() => mutation.mutate(null)}>Entfernen</button>}
    {parsed.kind === "invalid" && <span role="alert" className="text-xs text-[#c2413b]">Positive Zahl eingeben</span>}
    {parsed.kind === "empty" && currentStop !== null && <span className="text-xs text-[#687386]">Zum Löschen „Entfernen“ wählen</span>}
    {!isDirty && currentStop != null && parsed.kind === "value" && <StopDistance position={position} />}
    {mutation.isPending ? <span className="text-xs text-[#687386]">speichert</span> : null}
    {mutation.isError ? <span className="text-xs text-[#c2413b]">Fehler</span> : null}
  </div>;
}

function EmptyPortfolio() {
  return <div className="rounded-[14px] border border-[#e3e8ef] bg-white p-5"><div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between"><div><h2 className="font-semibold text-[#172033]">Keine offenen Positionen</h2><p className="mt-1 text-sm text-[#687386]">Importiere dein Depot, damit Portfolio und Verkaufsmonitor echte Daten nutzen.</p></div><Link className="inline-flex items-center justify-center gap-2 rounded-[9px] bg-[#0f766e] px-4 py-2 text-sm font-semibold text-white" href="/portfolio/imports"><Upload size={16} /> Import öffnen</Link></div></div>;
}

function columnLabel(id: string) {
  return ({ ticker: "Position", market_value: "Positionswert", current_price: "Stückpreis", after_hours: "After Market", pnl_pct: "P&L %", pnl_abs: "P&L absolut", weight_pct: "Gewicht", atr_pct: "ATR", beta_balancer_score: "Beta-Balancer", risk_contribution: "Risikobeitrag", stop_price: "Stopp", position_loss_risk: "Verlustrisiko", status: "Status" } as Record<string, string>)[id] ?? id;
}

function readStoredState<T>(key: string, fallback: T): T {
  try { const raw = window.localStorage.getItem(storageKey(key)); return raw ? JSON.parse(raw) as T : fallback; } catch { return fallback; }
}

function invalidatePortfolioTable(queryClient: ReturnType<typeof useQueryClient>) {
  void queryClient.invalidateQueries({ queryKey: ["portfolio-snapshot"] });
  void queryClient.invalidateQueries({ queryKey: ["portfolio-positions"] });
  void queryClient.invalidateQueries({ queryKey: ["portfolio-curve"] });
  void queryClient.invalidateQueries({ queryKey: ["sell-ranking"] });
}

function formatEditableNumber(value: number | null | undefined) { return typeof value === "number" && Number.isFinite(value) ? String(Number(value.toFixed(2))) : ""; }
function numbersEqual(left: number | null, right: number | null) { return left === null || right === null ? left === right : Math.abs(left - right) < 0.0001; }
