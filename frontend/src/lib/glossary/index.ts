import entries from "./entries.json" with { type: "json" };
import aliases from "./aliases.json" with { type: "json" };

export const glossaryEntries = entries;
export type GlossaryEntry = (typeof entries)[number];
export const normalizeTerm = (text: string) => text.toLocaleLowerCase("de-DE").replace(/[–—-]/g, " ").replace(/[^\p{L}\p{N}%]+/gu, " ").trim().replace(/\s+/g, " ");
const lookup = new Map<string, GlossaryEntry>();
for (const entry of entries) {
  lookup.set(normalizeTerm(entry.label), entry);
  for (const name of entry.label.split(" / ")) {
    if (!lookup.has(normalizeTerm(name))) lookup.set(normalizeTerm(name), entry);
    const base = normalizeTerm(name.replace(/\s*\([^)]*\)\s*$/, ""));
    if (!lookup.has(base)) lookup.set(base, entry);
  }
}
for (const [alias, label] of Object.entries(aliases)) {
  const entry = lookup.get(normalizeTerm(label));
  if (entry) lookup.set(normalizeTerm(alias), entry);
}
const shortNames: Record<string, string> = {
  RS: "RS – Relative Stärke", SMA: "SMA – einfacher gleitender Durchschnitt", EMA: "EMA – exponentieller gleitender Durchschnitt",
  ATR: "ATR – Average True Range", EPS: "EPS – Gewinn je Aktie", ROE: "ROE – Eigenkapitalrendite", CMF: "CMF – Chaikin Money Flow",
  TWR: "TWR – zeitgewichtete Rendite", XIRR: "XIRR – persönliche, annualisierte Rendite", YoY: "YoY – Year over Year",
  MA: "MA / MA-Ordnung", HT: "HT – Handelstage", EW: "EW – Equal Weight / gleichgewichtet", FX: "FX / Wechselkurseffekt",
  FTD: "FTD – Follow-Through Day / Startschuss", Qualität: "Qualitätsscore", Dynamik: "Dynamikscore",
  Technical: "Technical-Score", Fundamental: "Fundamental-Score", Trend: "Moving-Average-Score", Chart: "Chart-Score / Chartverhalten",
  Technisch: "Technical-Score", "Tages-Score": "Tagesauswahl-Score", "Stopps": "Stoppabstand", "Stopp": "Stoppabstand",
  "EPS-Beschleunigung": "EPS-/Umsatzbeschleunigung", "Umsatz-Beschleunigung": "EPS-/Umsatzbeschleunigung",
  "Relative Stärke: Führungsqualität (K4)": "RS-Führungsqualität (K4)",
  "Relative Stärke: Verbesserung und Beschleunigung (K13)": "RS-Verbesserung und Beschleunigung (K13)",
  "Gewinn- und Umsatzwachstum im Einklang (K9)": "Gewinn- und Umsatzwachstum im Einklang (K9)",
  "Verkaufsdruck in Verlustwochen (K35)": "Verlustwochen / Verkaufsdruck in Verlustwochen (K35)",
  "Höhere Wochenhochs und -tiefs mit starkem Schluss (K38)": "Höhere Wochenhochs und -tiefs (K38)",
  "Moving Average": "Moving-Average-Score", Gesundheit: "Gesundheit / Health Score", "Group Rank": "Branchenrang / Group Rank",
  "5D Rank": "Rangänderung 5D / 20D", "20D Rank": "Rangänderung 5D / 20D", "RS High": "RS-Linie / RS High",
  "Gewinn/Verlust zum Vortagsschluss": "Gewinn/Verlust zum Vortagsschluss", "Closing Range Häufung": "Closing-Range-Häufung / schwache Closing Range",
  "Bärische Umkehrungen": "Bärische Intraday-Umkehrungen (10T)", "EPS YoY": "EPS-Wachstum letzte 3 Quartale",
  "Umsatz YoY": "Umsatzwachstum", "MA-Ordnung": "MA / MA-Ordnung", "Stau-Tage": "Stau-Tag / Stau-Tage (10T)",
  "Index": "Index / Marktbreite / Powertrend / Equal Weight / Volatilität – Kontextscores",
};
for (const [alias, label] of Object.entries(shortNames)) {
  const entry = lookup.get(normalizeTerm(label));
  if (entry) lookup.set(normalizeTerm(alias), entry);
}

export function findExplanation(label: string): GlossaryEntry | undefined {
  const key = normalizeTerm(label);
  const exact = lookup.get(key);
  if (exact) return exact;
  // Rendering expands comparison symbols; keep the same explanation for both forms.
  const comparison = key.replace(/ (?:mindestens|höchstens|mehr als|weniger als) /g, " ");
  if (lookup.has(comparison)) return lookup.get(comparison);
  const average = key.match(/^(\d+) (sma|ema)$/);
  if (average) return lookup.get(average[2]);
  const withoutWindow = key.replace(/\s+\d+\s*(t|ht|d)$/, "");
  if (lookup.has(withoutWindow)) return lookup.get(withoutWindow);
  // Labels often include a threshold or a reporting period after the term.
  return [...lookup.entries()].filter(([name]) => name.length >= 6 && key.startsWith(name + " "))
    .sort((a, b) => b[0].length - a[0].length)[0]?.[1];
}

export function splitAssessmentReason(text: string) {
  const separator = text.indexOf(": ", text.startsWith("Bonus: ") ? 7 : 0);
  return separator < 0 ? { label: text, detail: "" } : { label: text.slice(0, separator), detail: text.slice(separator + 2) };
}

export function findReasonExplanation(text: string): GlossaryEntry | undefined {
  const { label } = splitAssessmentReason(text);
  const key = normalizeTerm(label);
  // Full sentences and generated numeric thresholds are not standalone glossary terms.
  const generated: [RegExp, string][] = [
    [/^abstand \d+ (sma|ema)/, "Abstand zum gleitenden Durchschnitt – Risikowarnung"],
    [/^fundamentaldaten sind noch nicht/, "Fehlende Fundamentaldaten"],
    [/^(price cache fehlt|kurshistorie fehlt)/, "Fehlende oder zu kurze Kurshistorie"],
    [/^(nächste quartalszahlen|earnings in|earnings abstand)/, "Nahe Quartalszahlen / Earnings-Abstand"],
    [/^noch keine historische score vergleichsbasis/, "Score-Vergleichsbasis fehlt"],
    [/^bonus eps beschleunigung/, "EPS-/Umsatzbeschleunigung"],
    [/^bonus umsatz beschleunigung/, "EPS-/Umsatzbeschleunigung"],
  ];
  for (const [pattern, term] of generated) if (pattern.test(key)) return findExplanation(term);
  return findExplanation(label);
}

export const inlineTerms = ["RS-Rating", "Deemer Ratio", "Closing Range", "McClellan", "Drawdown", "Powertrend", "Margin Debt", "Beta", "SMA", "EMA", "ATR", "EPS", "ROE", "CMF", "VIX", "VXX", "FTD", "IBD", "SPY", "RSP", "QQEW", "TWR", "XIRR", "YoY", "CUSIP", "ISIN", "13F", "Cashflow", "Perzentil", "Profit Factor", "A/D-Linie", "A/D", "RS", "FX", "BMO", "AMC", "Gewinnpolster", "Akkumulation", "Distribution", "ATH"]
  .sort((a, b) => b.length - a.length);
