"use client";
import { useLayoutEffect, useRef, useState } from "react";
import { StopDistance } from "@/features/portfolio/stop-distance";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ChevronRight, Plus, Search } from "lucide-react";
import { api } from "@/lib/api/client";
import { positiveDecimalInput } from "@/lib/number-input";
import { useUiDraft } from "@/components/ui/ui-mode-provider";
import type {
  PortfolioPosition as Position,
  PortfolioSnapshot,
} from "@/lib/types/api";
import {
  matchesPositionFilter,
  needsQuoteReview,
  unitPrice,
  type PositionFilter,
} from "@/features/portfolio/depot-review";
import type { CalendarEvent } from "@/lib/desk";
import { Badge, company } from "./badge";
import { useStudioOptions, Overlay } from "./shell";
import { baseValue, date, Mini, money, num, percent, tone } from "./chart";

function PositionAmount({ value, currency }: { value: number | null; currency: string }) {
  if (value == null) return <>–</>;
  return <span className="positionAmount">
    {num(value)} <span>{currency === "EUR" ? "€" : currency}</span>
  </span>;
}

function EditStop({
  position: p,
  close,
}: {
  position: Position;
  close: () => void;
}) {
  const [value, setValue] = useState(
    String(p.stop_price ?? "").replace(".", ","),
  );
  const [confirm, remove] = useState(false);
  const queryClient = useQueryClient();
  const parsed = positiveDecimalInput(value);
  const save = useMutation({
    mutationFn: (price: number | null) =>
      api.updatePortfolioStop(p.ticker, price),
    onSuccess: async () => {
      await Promise.all(
        [
          "portfolio-snapshot",
          "portfolio-positions",
          "portfolio-curve",
          "sell-ranking",
          "home-dashboard",
          "overview-curve",
        ].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
      );
      close();
    },
  });
  const price = parsed.kind === "value" ? parsed.value : null;
  useUiDraft(
    value !== String(p.stop_price ?? "").replace(".", ",") || save.isPending,
  );
  return (
    <Overlay
      title={"Stopp für " + p.ticker}
      close={close}
      locked={save.isPending}
    >
      <div className="row">
        <Badge ticker={p.ticker} />
        <div>
          <b>{company(p.ticker, p.name) || p.ticker}</b>
          <div className="sub">
            Stückpreis {money(unitPrice(p), p.currency)} · {date(p.quote_as_of ?? p.price_as_of)}
          </div>
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (
            !save.isPending &&
            price != null &&
            price !== p.stop_price &&
            !confirm
          )
            save.mutate(price);
        }}
      >
        {confirm ? (
          <p>
            Den hinterlegten Stopp von {money(p.stop_price, p.currency)}{" "}
            entfernen?
          </p>
        ) : (
          <>
            <label htmlFor="stop">Stopp in {p.currency}</label>
            <input
              id="stop"
              autoFocus
              autoComplete="off"
              disabled={save.isPending}
              inputMode="decimal"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              aria-invalid={parsed.kind === "invalid"}
            />
            <p className="sub">
              {parsed.kind === "invalid"
                ? "Bitte eine positive Zahl eingeben."
                : price != null && price >= p.current_price
                  ? "Der Stopp liegt auf oder über dem letzten Kurs."
                  : "Der Stopp gilt im Dashboard. Es wird keine Order erteilt."}
            </p>
          </>
        )}
        {save.isError && (
          <p role="alert" className="down">
            Speichern fehlgeschlagen. Prüfe deinen Entwurf und versuche es
            erneut.
          </p>
        )}
        <div className="actions">
          {confirm ? (
            <>
              <button
                disabled={save.isPending}
                type="button"
                className="secondary"
                onClick={() => remove(false)}
              >
                Zurück
              </button>
              <button
                type="button"
                className="primary"
                disabled={save.isPending}
                onClick={() => save.mutate(null)}
              >
                Stopp entfernen
              </button>
            </>
          ) : (
            <>
              {p.stop_price != null && (
                <button
                  type="button"
                  className="secondary"
                  disabled={save.isPending}
                  onClick={() => remove(true)}
                >
                  Entfernen
                </button>
              )}
              <button
                type="submit"
                className="primary"
                disabled={
                  price == null || save.isPending || price === p.stop_price
                }
              >
                {save.isPending ? "Speichert …" : "Stopp speichern"}
              </button>
            </>
          )}
        </div>
      </form>
    </Overlay>
  );
}

const filters: [PositionFilter, string][] = [
  ["all", "Alle"],
  ["stop-hit", "Stopp erreicht"],
  ["missing-stop", "Ohne Stopp"],
  ["review", "Status prüfen"],
  ["quotes", "Kurse prüfen"],
  ["earnings", "Quartalszahlen"],
];
export function Positions({
  data,
  home = false,
  initial = "all",
  earnings = new Map(),
  onChange,
}: {
  data: PortfolioSnapshot;
  home?: boolean;
  initial?: PositionFilter;
  earnings?: Map<string, CalendarEvent>;
  onChange?: (filter: PositionFilter) => void;
}) {
  const { prefs } = useStudioOptions(),
    [editing, edit] = useState<Position | null>(null),
    [filter, setFilter] = useState(initial),
    [search, setSearch] = useState("");
  const [sort, order] = useState("value"),
    [asc, flip] = useState(false);
  const blocked = data.data_quality_status === "blocked";
  const c = data.currency,
    rows = data.positions;
  const amounts = (p: Position) => baseValue(p, c);
  const useBase = rows.every((p) => amounts(p) != null);
  const filtered = home
    ? (useBase
        ? [...rows].sort((a, b) => amounts(b)! - amounts(a)!)
        : rows
      ).slice(0, 5)
    : rows.filter(
        (p) =>
          matchesPositionFilter(p, filter, earnings) &&
          (company(p.ticker, p.name) + " " + p.ticker)
            .toLowerCase()
            .includes(search.trim().toLowerCase()),
      );
  function get(p: Position) {
    return sort === "day"
      ? p.daily_pnl_pct
      : sort === "ret"
        ? p.pnl_pct
        : sort === "price"
          ? unitPrice(p)
          : useBase
            ? amounts(p)
            : null;
  }
  const sorted = [...filtered].sort((a, b) => {
    const x = get(a),
      y = get(b);
    if (sort === "ticker")
      return a.ticker.localeCompare(b.ticker) * (asc ? 1 : -1);
    return x == null || y == null
      ? (x == null ? 1 : 0) - (y == null ? 1 : 0)
      : (x - y) * (asc ? 1 : -1);
  });
  const tableWrap = useRef<HTMLDivElement>(null);
  const hasRows = sorted.length > 0;
  useLayoutEffect(() => {
    const wrap = tableWrap.current;
    if (!wrap || home || prefs.hidden) return;
    // Measure real amounts and currency units. Reconsider the column on rotation.
    const mobile = window.matchMedia("(max-width: 780px)");
    const fit = () => {
      wrap.removeAttribute("data-hide-value");
      if (mobile.matches && wrap.scrollWidth > wrap.clientWidth) {
        wrap.setAttribute("data-hide-value", "");
      }
    };
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(wrap);
    document.fonts.addEventListener("loadingdone", fit);
    mobile.addEventListener("change", fit);
    return () => {
      observer.disconnect();
      document.fonts.removeEventListener("loadingdone", fit);
      mobile.removeEventListener("change", fit);
      wrap.removeAttribute("data-hide-value");
    };
  }, [home, prefs.hidden, prefs.compact, data, filter, search, sort, hasRows]);

  function head(key: string, name: string, cls = "") {
    return (
      <th
        className={cls}
        aria-sort={
          sort === key ? (asc ? "ascending" : "descending") : undefined
        }
      >
        <button
          onClick={() => {
            flip(sort === key ? !asc : key === "ticker");
            order(key);
          }}
        >
          {name}
          {key === sort && (asc ? <ArrowUp /> : <ArrowDown />)}
        </button>
      </th>
    );
  }
  return (
    <div className="fin" id={home ? "groesste-positionen" : "positionen"}>
      {home ? (
        <div className="tableHead between">
          <h2>
            {useBase && !prefs.hidden ? "Größte Positionen" : "Positionen"}
          </h2>
          <Link className="link" href="/portfolio">
            Zum Depot{" "}
            <ArrowUp size={15} style={{ transform: "rotate(90deg)" }} />
          </Link>
        </div>
      ) : (
        <>
          <div className="tabs">
            {filters.map(([id, label]) => {
              const count = rows.filter((p) =>
                matchesPositionFilter(p, id, earnings),
              ).length;
              return count || id === filter || id === "all" ? (
                <button
                  key={id}
                  aria-pressed={filter === id}
                  className={filter === id ? "chosen" : ""}
                  onClick={() => {
                    setFilter(id);
                    onChange?.(id);
                    setSearch("");
                  }}
                >
                  {label}
                  <span className="count">{count}</span>
                </button>
              ) : null;
            })}
          </div>
          {rows.length > 6 && (
            <label className="findPosition">
              <Search size={16} />
              <input
                aria-label="Position suchen"
                value={search}
                placeholder="Ticker oder Name"
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
          )}
        </>
      )}
      {!!sorted.length ? (
        <div className="tableWrap" ref={tableWrap}>
          <table
            aria-label="Depotpositionen"
            className={prefs.compact ? "dense" : ""}
          >
            <thead>
              <tr>
                {head("ticker", "Wertpapier")}
                {head("day", "Tag", home ? "" : "desktop")}
                <th className="medium">1 Monat</th>
                {!prefs.hidden &&
                  head("value", "Positionswert", home ? "desktop" : "positionValue")}
                {head("ret", "Seit Kauf", home ? "" : "desktop")}
                {head("price", "Stückpreis", home ? "desktop" : "")}
                <th className={home ? "desktop" : ""}>Stopp</th>
                <th
                  aria-label="Verkaufsmonitor"
                  className="desktop arrowcell"
                />
              </tr>
            </thead>
            <tbody>
              {sorted.map((p, i) => {
                const quote = needsQuoteReview(p),
                  event = earnings.get(p.ticker),
                  url = "/stocks/" + encodeURIComponent(p.ticker);
                return (
                  <tr key={p.position_id || p.ticker + i}>
                    <td>
                      <Link className="name" href={url}>
                        <Badge ticker={p.ticker} />
                        <span>
                          <b>{p.ticker}</b>
                          {company(p.ticker, p.name) && (
                            <small>{company(p.ticker, p.name)}</small>
                          )}
                          {quote && <small className="warn">Kurs prüfen</small>}
                          {event && <small>{date(event.date)}</small>}
                        </span>
                      </Link>
                    </td>
                    <td
                      className={home ? "" : "desktop"}
                      title={
                        date(p.previous_close_date) +
                        " – " +
                        date(p.price_as_of)
                      }
                    >
                      <span className={tone(p.daily_pnl_pct)}>
                        {percent(p.daily_pnl_pct)}
                      </span>
                    </td>
                    <td className="medium">
                      <Mini ticker={p.ticker} />
                    </td>
                    {!prefs.hidden && (
                      <td className={home ? "desktop" : "positionValue"}>
                        <PositionAmount
                          value={blocked && quote ? null : amounts(p) ?? p.market_value}
                          currency={amounts(p) != null && c ? c : p.currency}
                        />
                        {!home && Number.isFinite(p.weight_pct) && (
                          <small className="positionShare">Anteil {num(p.weight_pct, 1)} %</small>
                        )}
                      </td>
                    )}
                    <td className={home ? "" : "desktop"}>
                      <span className={tone(p.pnl_pct)}>
                        {p.entry_price > 0 && p.current_price > 0
                          ? percent(p.pnl_pct)
                          : "–"}
                      </span>
                    </td>
                    <td className={home ? "desktop" : ""}>
                      <PositionAmount value={unitPrice(p)} currency={p.currency} />
                      {!home && p.quote_status === "current" && p.daily_pnl_pct != null && (
                        <small className={"priceDay " + tone(p.daily_pnl_pct)}>Tag {percent(p.daily_pnl_pct)}</small>
                      )}
                      <small className="stamp desktop">{date(p.quote_as_of ?? p.price_as_of)}</small>
                    </td>
                    <td className={home ? "desktop" : ""}>
                      <button
                        className={p.stop_price != null ? "stop" : "stop warn"}
                        onClick={() => edit(p)}
                        aria-label={p.ticker + " Stopp bearbeiten"}
                      >
                        {p.stop_price != null ? (
                          <span>
                            <PositionAmount value={p.stop_price} currency={p.currency} />
                            <StopDistance position={p} />
                          </span>
                        ) : (
                          <>
                            <Plus size={14} />
                            Stopp<span className="desktop"> setzen</span>
                          </>
                        )}
                      </button>
                    </td>
                    <td className="desktop arrowcell">
                      <Link
                        href={"/sell-monitor/" + encodeURIComponent(p.ticker)}
                        aria-label={p.ticker + " Verkaufsmonitor"}
                      >
                        <ChevronRight size={17} />
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">
          {rows.length
            ? "Keine Treffer für diese Auswahl."
            : "Keine offenen Positionen."}
        </p>
      )}
      {editing && <EditStop position={editing} close={() => edit(null)} />}
    </div>
  );
}
