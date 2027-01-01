"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Check,
  Plus,
  CandlestickChart,
  TrendingUp,
  ChevronRight,
} from "lucide-react";
import { api } from "@/lib/api/client";
import type { PriceRange } from "@/lib/types/api";
import { Badge, company } from "./badge";
import {
  useChartRange,
  date,
  money,
  num,
  percent,
  Plot,
  tone,
  useHistory,
} from "./chart";

function Follow({ ticker }: { ticker: string }) {
  const client = useQueryClient();
  const q = useQuery({
    queryKey: ["workspace"],
    queryFn: api.workspace,
    staleTime: 30000,
  });
  const add = useMutation({
    mutationFn: () => api.addWorkspaceTicker(ticker),
    onSuccess: async (state) => {
      if (state.source !== "database") throw new Error();
      client.setQueryData(["workspace"], state);
      await Promise.all(
        ["desk", "home-dashboard"].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      );
    },
  });
  return (
    <div className="follow">
      {q.data?.watchlist.includes(ticker) ? (
        <Link href="/workspace" className="secondary up">
          <Check size={16} />
          Watchlist
        </Link>
      ) : (
        <button
          className="secondary"
          disabled={add.isPending || q.data?.source !== "database"}
          onClick={() => add.mutate()}
        >
          <Plus size={16} />
          Watchlist
        </button>
      )}
      {(add.isError || q.isError) && (
        <small role="alert">Watchlist nicht verfügbar</small>
      )}
    </div>
  );
}
export function StockIntro({
  ticker,
  summary,
  navigation,
}: {
  ticker: string;
  summary: boolean;
  navigation: React.ReactNode;
}) {
  const [range, set] = useChartRange<PriceRange>("stock-range", "6m", [
      "1m",
      "3m",
      "6m",
      "1y",
      "2y",
      "5y",
    ]),
    [bars, choose] = useState(true);
  const history = useHistory(ticker, summary ? range : "1y");
  const q = useQuery({
    queryKey: ["stock-assessment", ticker],
    queryFn: () => api.stockAssessment(ticker),
    enabled: summary,
    staleTime: 60000,
  });
  const a = q.data,
    h = history.data,
    last = h?.last_close,
    first = h?.points[0]?.close;
  const ready =
    !!h?.points.length &&
    h.points.every((p) => p.high != null && p.low != null && p.open != null);
  const score = a?.scores.overall;
  const parts = a
    ? ([
        ["Technik", a.scores.technical],
        [
          "Fundamentaldaten",
          a.fundamentals_available ? a.scores.fundamental : null,
        ],
        ["Chartverhalten", a.scores.chart_behavior],
        ["Gleitende Durchschnitte", a.scores.moving_averages],
      ] as const)
    : [];
  return (
    <>
      <div className="fin">
        <Link href="/stocks" className="link">
          <ArrowLeft />
          Alle Aktien
        </Link>
        <div className="stockHeading">
          <Badge ticker={ticker} big />
          <div>
            <h1>{company(ticker, h?.name) || ticker}</h1>
            <p className="sub">
              {company(ticker, h?.name) ? ticker + " · " : ""}
              {date(h?.last_date)}
              {h && h.data_status !== "fresh" ? " · Kurs prüfen" : ""}
            </p>
          </div>
          <Follow key={ticker} ticker={ticker} />
        </div>
      </div>
      <div className="stockSections">{navigation}</div>
      <div className="fin">
        {summary && (
          <div className="overview stockOverview">
            <section aria-label="Kursentwicklung">
              <div className="metric">Kurs in {h?.currency || "–"}</div>
              <div className="money">
                {num(last)}
                <span>{h?.currency === "EUR" ? "€" : h?.currency}</span>
              </div>
              {first != null && first > 0 && last != null && (
                <div className={"profit " + tone(last - first)}>
                  <b>
                    {last > first ? "+" : ""}
                    {money(last - first, h?.currency)}
                  </b>{" "}
                  ({percent(100 * (last / first - 1))}){" "}
                  <span className="sub">
                    seit {date(h?.first_date || h?.points[0]?.date)}
                  </span>
                </div>
              )}
              <div className="controls">
                <div className="legend">
                  <button
                    disabled={!ready}
                    className={bars && ready ? "up" : ""}
                    aria-pressed={bars && ready}
                    onClick={() => choose(true)}
                  >
                    <CandlestickChart size={17} />
                    Kerzen
                  </button>
                  <button
                    className={!bars || !ready ? "up" : ""}
                    onClick={() => choose(false)}
                    aria-pressed={!bars || !ready}
                  >
                    <TrendingUp size={17} />
                    Linie
                  </button>
                </div>
                <div className="seg">
                  {(["1m", "3m", "6m", "1y", "2y", "5y"] as const).map((v) => (
                    <button
                      key={v}
                      onClick={() => set(v)}
                      aria-pressed={range === v}
                      className={range === v ? "chosen" : ""}
                    >
                      {v.toUpperCase().replace("Y", "J")}
                    </button>
                  ))}
                </div>
              </div>
              {history.isPending ? (
                <div className="loading">Kurse werden geladen …</div>
              ) : history.isError ? (
                <div role="alert" className="status">
                  Kursdaten fehlen.{" "}
                  <button onClick={() => history.refetch()}>
                    Erneut versuchen
                  </button>
                </div>
              ) : (
                <Plot
                  key={range}
                  points={
                    h?.points.map((bar) => ({
                      date: bar.date,
                      value: bar.close,
                      bar,
                    })) ?? []
                  }
                  label={ticker + " Kursverlauf"}
                  unit={h?.currency}
                  candles={bars && ready}
                />
              )}
              <div className="between kpiRow">
                <details className="quiet">
                  <summary>Kursstand & Quelle</summary>
                  <p>
                    {h?.source === "database"
                      ? "Gespeicherte Kurse"
                      : "Kursquelle fehlt"}{" "}
                    · {date(h?.last_date)} · erwartet {date(h?.expected_as_of)}
                  </p>
                </details>
                <a href="#aktien-aktionen" className="link">
                  Aktionen <ChevronRight />
                </a>
              </div>
            </section>
            <aside aria-label="Aktienbewertung">
              <h2>Aktienbewertung</h2>
              {q.isPending ? (
                <p className="status">Bewertung wird geladen …</p>
              ) : q.isError || !a || a.source === "missing" ? (
                <p className="status">Bewertung nicht verfügbar.</p>
              ) : (
                <>
                  <div className="indicator">
                    {num(score, 0)}
                    <span>/ 100</span>
                  </div>
                  <div
                    className="meter"
                    style={
                      {
                        "--amount":
                          Math.max(0, Math.min(score ?? 0, 100)) + "%",
                      } as React.CSSProperties
                    }
                  />
                  <div className="insight">
                    <b>{a.verdict_label}</b>
                    <p>{a.verdict_text}</p>
                    <small>
                      {date(a.as_of)}
                      {a.data_status !== "fresh" ? " · Daten prüfen" : ""}
                      {a.overall_v2?.status === "limited"
                        ? " · Eingeschränkte Bewertung"
                        : ""}
                    </small>
                  </div>
                  {parts.map(([name, value]) => (
                    <div key={name} className="signal">
                      <div>{name}</div>
                      {value != null && (
                        <span className="partMeter" aria-hidden="true">
                          <i
                            style={{
                              width: Math.min(100, Math.max(0, value)) + "%",
                            }}
                          />
                        </span>
                      )}
                      <b>{num(value, 0)}</b>
                    </div>
                  ))}
                  {a.earnings && (
                    <p className="status">
                      {a.earnings.trading_days ?? "–"} Handelstage bis zu den
                      Quartalszahlen
                    </p>
                  )}
                </>
              )}
            </aside>
          </div>
        )}
      </div>
    </>
  );
}
