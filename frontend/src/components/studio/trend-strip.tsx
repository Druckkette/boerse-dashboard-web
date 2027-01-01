import { useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  Settings2,
  Zap,
} from "lucide-react";
import { indexQuoteLabel, marketTone } from "@/features/home/home-ui";
import { marketHeadline } from "@/features/market/market-journal-presentation";
import { powerTrendPresentation } from "@/features/market/powertrend-card";
import type { HomeDashboard } from "@/lib/types/api";
import { date, Mini, num, percent, tone } from "./chart";

type Market = HomeDashboard["market"];
type Index = Market["indices"][number];

function signal(index: Index, completed?: string | null) {
  const { phase, phase_status: status, phase_as_of: asOf } = index;
  if (status === "missing" || !phase || !asOf)
    return ["neutral", "Ampel fehlt"];
  if (status === "stale" || (completed && asOf !== completed))
    return ["neutral", "Ampel veraltet"];
  if (status === "partial") return ["neutral", "Ampel unvollständig"];
  const color = marketTone(phase);
  if (status !== "available" || color === "neutral" || phase === "mixed")
    return ["neutral", "Phase offen"];
  const label = { good: "Grün", bad: "Rot", warning: "Gelb" }[color];
  const description =
    index.market_status === "rally_attempt" && phase === "rot"
      ? "Rallyversuch"
      : index.market_status === "confirmed_uptrend" && phase === "gruen"
        ? "Aufwärtstrend"
        : marketHeadline(phase).replace(/\.$/, "");
  return [color, description, label];
}

function IndexSummary({
  index,
  completed,
  expanded,
}: {
  index: Index;
  completed?: string | null;
  expanded: boolean;
}) {
  const [color, label, colorName] = signal(index, completed);
  const quote = index.quote;
  const change = quote ? quote.change_pct : index.change_pct;
  const status = quote?.status ?? index.status;
  const price = quote?.price ?? index.close;
  const power =
    color !== "neutral" && index.powertrend?.enabled
      ? powerTrendPresentation(index.powertrend.state)
      : null;
  const quality =
    color !== "neutral" && index.trend_quality?.as_of === index.phase_as_of
      ? index.trend_quality
      : null;
  const quoteLabel =
    status === "missing" || price == null
      ? "Kurs fehlt"
      : indexQuoteLabel(quote, index.as_of);
  const warning =
    status === "partial"
      ? "Vergleich fehlt"
      : status === "stale"
        ? "Kurs veraltet"
        : "";
  const quoteDiffers =
    (quote && quote.kind !== "close") ||
    (quote?.as_of || index.as_of) !== index.phase_as_of;
  const showQuote =
    expanded ||
    warning ||
    quoteDiffers ||
    status === "missing" ||
    price == null;
  const showPower = power && (expanded || index.powertrend?.state !== "off");
  const showPhaseDate =
    expanded ||
    quoteDiffers ||
    !completed ||
    index.phase_as_of !== completed ||
    color === "neutral";
  const since = color !== "neutral" && index.last_changed_at;
  return (
    <Link
      className="indexSummary"
      href={"/market?ticker=" + encodeURIComponent(index.ticker)}
    >
      <span className="indexName">
        <b>{index.ticker}</b>
        {index.label && index.label !== index.ticker && (
          <span>{index.label}</span>
        )}
      </span>
      <span className="indexPhase">
        <span className="trendSignal" data-signal={color}>
          <i aria-hidden="true" />
          <span>
            {colorName && <span className="indexColor">{colorName} · </span>}
            {label}
          </span>
        </span>
      </span>
      <span className="indexSince">
        {since ? (
          <>
            <span className="sinceLabel">Seit </span>
            {date(since)}
          </>
        ) : (
          "–"
        )}
      </span>
      <b className="indexQuote">{num(price)}</b>
      <span className={"indexDay " + tone(change)}>
        <span className="sr-only">1 Tag </span>
        {percent(change)}
      </span>
      <span className="indexSpark">
        <Mini ticker={index.ticker} />
      </span>
      <span className="indexQuality">
        {quality ? (
          <>
            <span className="sr-only">Trendqualität </span>
            <span className="qualityBar" aria-hidden="true">
              {Array.from({ length: quality.total_count }, (_, i) => (
                <i key={i} data-met={i < quality.passed_count} />
              ))}
            </span>
            {quality.passed_count}/{quality.total_count}
          </>
        ) : (
          "–"
        )}
      </span>
      <ChevronRight className="indexArrow" size={16} aria-hidden="true" />
      {(expanded || showQuote || showPower || showPhaseDate) && (
        <span className="indexDetail">
          {showPhaseDate && (
            <span>
              {index.phase_as_of && index.phase_status !== "missing"
                ? "Ampel vom " + date(index.phase_as_of)
                : "Kein bestätigter Ampelstand"}
            </span>
          )}
          {showQuote && (
            <span>
              {quoteLabel}
              {warning && <strong className="warn"> · {warning}</strong>}
            </span>
          )}
          {expanded && quality && (
            <span className="mobileQuality">
              Trendqualität {quality.passed_count}/{quality.total_count}
            </span>
          )}
          {expanded &&
            color !== "neutral" &&
            index.active_dist_count != null && (
              <span>Distribution im Zyklus {index.active_dist_count}</span>
            )}
          {showPower && (
            <span className="powerState" data-signal={power.tone}>
              <Zap size={13} />
              {power.label.replace("⚡ ", "")}
            </span>
          )}
        </span>
      )}
    </Link>
  );
}

export function TrendStrip({ market }: { market: Market }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <section
      id="marktlage"
      aria-labelledby="trend-heading"
      className="trendStrip"
    >
      <div className="trendHeader">
        <h2 id="trend-heading">Trendampeln</h2>
        <Link
          className="link"
          href="/settings#marktampel"
          title="Marktampel-Logik ändern"
        >
          <Settings2 size={15} />
          {market.logic === "ibd"
            ? "IBD-Logik"
            : market.logic === "current"
              ? "Buchlogik"
              : "Ampellogik"}
        </Link>
        {!!market.indices.length && (
          <button
            type="button"
            className="link indexToggle"
            aria-expanded={expanded}
            aria-controls="index-rows"
            onClick={() => setExpanded(!expanded)}
          >
            Details <ChevronDown size={15} />
          </button>
        )}
        <Link
          className="link indexLink"
          aria-label="Marktübersicht"
          href="/market"
        >
          Marktübersicht <ArrowUpRight size={14} />
        </Link>
      </div>
      <div className="indexGrid" id="index-rows">
        {!!market.indices.length && (
          <div className="indexColumns" aria-hidden="true">
            <span className="indexName">Index</span>
            <span className="indexPhase">Trendampel</span>
            <span className="indexSince">Seit</span>
            <span className="indexQuote">Kurs</span>
            <span className="indexDay">1 Tag</span>
            <span className="indexSpark">1 Monat</span>
            <span className="indexQuality">Trendqualität</span>
          </div>
        )}
        {market.indices.map((index) => (
          <IndexSummary
            key={index.ticker}
            expanded={expanded}
            index={index}
            completed={market.session?.last_completed_as_of}
          />
        ))}
      </div>
      {(!market.indices.length ||
        market.status === "missing" ||
        market.status === "partial") && (
        <p className="status" role="status">
          {market.summary?.split(". ")[0] || "Marktdaten unvollständig"}
        </p>
      )}
    </section>
  );
}
