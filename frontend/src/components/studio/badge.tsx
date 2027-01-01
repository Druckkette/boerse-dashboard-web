"use client";

import Image from "next/image";
import { useState } from "react";
import sheets from "./logo-sheets.json";
import styles from "./badge.module.css";

const companies: Record<string, string> = {
  MSFT: "Microsoft",
  GOOG: "Alphabet",
  GOOGL: "Alphabet",
  V: "Visa",
  META: "Meta Platforms",
  NFLX: "Netflix",
  ADBE: "Adobe",
  AMZN: "Amazon",
  TSM: "TSMC",
  NVDA: "NVIDIA",
  AAPL: "Apple",
  TSLA: "Tesla",
  AVGO: "Broadcom",
  AMD: "AMD",
  MA: "Mastercard",
  JPM: "JPMorgan Chase",
  ORCL: "Oracle",
  PLTR: "Palantir",
  COST: "Costco",
  WMT: "Walmart",
};
export function company(ticker: string, name?: string | null) {
  return name && name !== ticker
    ? name
    : Object.hasOwn(companies, ticker)
      ? companies[ticker]
      : "";
}
// Match the complete symbol. The same prefix can represent different companies
// on different exchanges. Only explicitly verified listings share an icon.
const listings = new Map([
  ["NVD.DE","NVDA"], ["NVD.F","NVDA"], ["SAP.DE","SAP"],
  ["ASML.AS","ASML"], ["BRK-A","BRK.A"], ["BRK-B","BRK.B"],
]);
const icons = new Map([["SNDK","sandisk.ico"],["ARKK.L","ark-invest.png"]]);
const logos = new Map<string, { src: string; index: number }>();
for (const [id, symbols] of sheets) {
  const src = "/company-logos/" + id + ".webp";
  symbols.split(" ").forEach((symbol,index) => logos.set(symbol, {src,index}));
}

export function Badge({
  ticker,
  big = false,
}: {
  ticker: string;
  big?: boolean;
}) {
  const symbol = ticker.trim().toUpperCase();
  const key = listings.get(symbol) ?? symbol;
  const logo = logos.get(key);
  const icon = icons.get(key);
  const [unavailable, setUnavailable] = useState<string>();
  const showLogo = logo && unavailable !== logo.src;
  const showIcon = icon && unavailable !== icon;
  return (
    <span
      aria-hidden="true"
      className={["logo", styles.badge, big ? "big" : ""].join(" ")}
      data-logo={showLogo || showIcon ? key : undefined}
    >
      {showIcon ? (
        <Image src={"/company-logos/"+icon} width={32} height={32} alt="" unoptimized
          className={styles.single} onError={() => setUnavailable(icon)} />
      ) : showLogo ? (
        <Image
          src={logo.src}
          alt=""
          unoptimized
          width={336}
          height={336}
          className={styles.sheet}
          style={{ left: -(logo.index % 6) * 100 + "%", top: -Math.floor(logo.index / 6) * 100 + "%" }}
          onError={() => setUnavailable(logo.src)}
        />
      ) : symbol.slice(0, 2)}
    </span>
  );
}
