"use client";
import { useState } from "react";
import Link from "next/link";
import { Plus, ChevronRight, Settings2 } from "lucide-react";
import { useDeskChange } from "@/features/desk/shared";
import { GlobalStockSearch } from "@/components/ui/header-tools";
import {
  deskApi,
  stageLabels,
  type Watchlist,
  type WatchItem,
} from "@/lib/desk";
import { date, money, percent, tone, useHistory } from "./chart";
import { Spark } from "@/features/home/overview-chart";
import { Badge, company } from "./badge";
import { Overlay } from "./shell";
function Row({ item }: { item: WatchItem }) {
  const q = useHistory(item.ticker, "1m"),
    p = q.data,
    href = "/stocks/" + encodeURIComponent(item.ticker);
  return (
    <tr>
      <td>
        <Link className="name" href={href}>
          <Badge ticker={item.ticker} />
          <span>
            <b>{item.ticker}</b>
            <small>
              {company(item.ticker, p?.name) || stageLabels[item.stage]}
            </small>
          </span>
        </Link>
      </td>
      <td>
        {q.isFetching && !p ? "…" : money(p?.last_close, p?.currency)}
        <small className="stamp">
          {date(p?.last_date)}
          {p?.data_status === "fresh" ? "" : q.isFetched ? " · prüfen" : ""}
        </small>
      </td>
      <td className={tone(p?.change_pct)}>{percent(p?.change_pct)}</td>
      <td className="medium">
        <span className="mini">
          {p && (
            <Spark
              label="Monatsverlauf"
              values={p.points.map((v) => v.close)}
            />
          )}
        </span>
      </td>
      <td className="desktop">{stageLabels[item.stage]}</td>
      <td className="desktop">
        <Link
          href={
            "/workspace?ticker=" + encodeURIComponent(item.ticker) + "#einstieg"
          }
          className="link"
        >
          Einstieg planen <ChevronRight size={16} />
        </Link>
      </td>
    </tr>
  );
}
export function StudioWatch({
  list,
  revision,
  lists,
  select,
  manage,
}: {
  list: Watchlist;
  lists: Watchlist[];
  revision: number;
  select: (id: string) => void;
  manage: () => void;
}) {
  const [adding, show] = useState(false),
    [limit, more] = useState(10),
    [issue, set] = useState("");
  const save = useDeskChange((ticker: string) =>
    deskApi.save(
      "watchlists",
      {
        name: list.name,
        items: [
          ...list.items,
          { ticker, note: "", tags: [], stage: "discovered" as const },
        ],
      },
      revision,
      list.id,
    ),
  );
  return (
    <div className="fin" id="watchlists">
      <div className="between kpiRow">
        <h1>Watchlist</h1>
        <button
          className="primary"
          onClick={() => {
            set("");
            show(true);
          }}
          disabled={list.items.length >= 100}
        >
          <Plus size={16} />
          Aktie hinzufügen
        </button>
      </div>
      <div className="tabs">
        {lists.map((l) => (
          <button
            key={l.id}
            className={l.id === list.id ? "chosen" : ""}
            aria-pressed={l.id === list.id}
            onClick={() => {
              select(l.id);
              more(10);
            }}
          >
            {l.name}
            <span className="count">{l.items.length}</span>
          </button>
        ))}
      </div>
      {list.items.length ? (
        <div className="tableWrap">
          <table>
            <thead>
              <tr>
                <th>Aktie</th>
                <th>Kurs</th>
                <th>1 Monat</th>
                <th className="medium">Verlauf</th>
                <th className="desktop">Status</th>
                <th className="desktop">Planung</th>
              </tr>
            </thead>
            <tbody>
              {list.items.slice(0, limit).map((item) => (
                <Row key={item.ticker} item={item} />
              ))}
            </tbody>
          </table>
          {list.items.length > limit && (
            <button className="link" onClick={() => more(limit + 10)}>
              Weitere Aktien anzeigen
            </button>
          )}
        </div>
      ) : (
        <p className="empty">
          Füge deine erste Aktie hinzu, um Kurse und Veränderungen zu verfolgen.
        </p>
      )}
      <button type="button" className="link" onClick={manage}>
        <Settings2 size={16} />
        Listen, Notizen und Status verwalten
      </button>
      {adding && (
        <Overlay
          locked={save.isPending}
          title="Aktie hinzufügen"
          close={() => show(false)}
        >
          <p className="sub">{list.name}</p>
          <div className="stockPicker">
            <GlobalStockSearch
              disabled={save.isPending}
              onPick={(ticker) => {
                if (list.items.some((row) => row.ticker === ticker)) {
                  set("Diese Aktie ist schon in der Liste.");
                  return;
                }
                set("");
                save.mutate(ticker, { onSuccess: () => show(false) });
              }}
            />
          </div>
          {(issue || save.error) && (
            <p role="alert" className="down">
              {issue || save.error?.message}
            </p>
          )}
        </Overlay>
      )}
    </div>
  );
}
