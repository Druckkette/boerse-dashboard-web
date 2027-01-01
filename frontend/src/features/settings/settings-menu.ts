const personal = [
  { id: "design", label: "Darstellung", href: "/settings#darstellung", terms: "design studio farbschema dunkel kompakt tabellen übersicht module depotbeträge" },
  { id: "account", label: "Mein Konto", href: "/settings#konto", terms: "name passwort e-mail abmelden geräte sitzungen" },
  { id: "app", label: "App & Push", href: "/settings#app", terms: "pwa installieren homescreen home bildschirm geräte browser web push benachrichtigungen test iphone android" },
  { id: "keys", label: "Persönliche Zugänge", href: "/settings#zugaenge", terms: "pushover token schlüssel api key testbetrieb benachrichtigungen versand" },
] as const;

const strategy = [
  { id: "investment", label: "Marktampel & Bewertung", href: "/settings#marktampel", terms: "investmentmodell ibd buchlogik powertrend aktien ranking gewichtung score fundamental technik chart moving average" },
  { id: "risk", label: "Portfolio & Risiko", href: "/settings#risiko", terms: "risikomodell position ziel risikobeitrag depotverlust warnschwelle" },
  { id: "sell", label: "Verkaufsregeln", href: "/settings#sell-strategy", terms: "verkaufsstrategie aktienregeln stop loss grenzen baukästen" },
  { id: "monitor", label: "Positionsmonitor", href: "/settings#monitor", terms: "überwachung alerts atr referenz periode intervall schwelle lookback" },
  { id: "notifications", label: "Benachrichtigungen", href: "/settings#notifications", terms: "alarme alerts pushover push versand zeiten ma atr eskalation zustellung protokoll testnachricht" },
] as const;

const administration = [
  { id: "system", label: "System & Daten", href: "/admin", terms: "dienste status datenqualität datenjobs worker rs quelle ratings csv" },
  { id: "sources", label: "Datenquellen & API", href: "/admin/sources", terms: "schlüssel zugänge konfiguration alpaca alpha vantage marketaux financial modeling prep fmp sec api key secrets" },
  { id: "operations", label: "Datenbank & Betrieb", href: "/admin/operations", terms: "postgres neon server sicherheit security deployment konfiguration dienste neustart" },
  { id: "setup", label: "Einrichtung", href: "/admin/setup", terms: "setup erststart installation schritte" },
  { id: "jobs", label: "Zentrale Aufträge", href: "/admin/jobs", terms: "jobs worker aktualisieren datenverwaltung 13f mapping datenqualität marktdaten" },
  { id: "users", label: "Nutzerkonten", href: "/admin/accounts", terms: "zugriff benutzer mitglieder einladung einladen sperren passwort sitzungen" },
] as const;

const shortcuts = [
  { id: "imports", label: "Depot importieren", href: "/portfolio/imports", terms: "trade republic csv transaktionen" },
  { id: "tasks", label: "Meine Aufträge", href: "/jobs", terms: "jobs archiv neu bewerten" },
] as const;

export type SettingArea = (typeof personal | typeof strategy | typeof administration | typeof shortcuts)[number];
export type SettingId = SettingArea["id"];

function normalize(value: string) {
  return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ß/g, "ss");
}

export function menuGroups(admin: boolean, query: string) {
  const groups = [
    { label: "Mein Bereich", items: personal },
    { label: "Strategie & Depot", items: strategy },
    ...(admin ? [{ label: "Administration", items: administration }] : []),
    { label: "Schnellzugriff", items: shortcuts },
  ];
  const words = normalize(query.trim()).split(/\s+/);
  return groups.map(({label, items}) => ({
    label,
    items: items.filter(item => {
      const personalProvider = item.id === "keys" && !admin ? "fmp financial modeling prep" : "";
      const index = normalize([label, item.label, item.terms, personalProvider].join(" "));
      return words.every(word => index.includes(word));
    }),
  })).filter(group => group.items.length);
}

// Returning to a cached settings page can append its fragment a second time.
export function settingsHash(hash: string) {
  return hash.replace(/^(#[a-z-]+)(?:\1)+$/, "$1");
}

export function currentArea(path: string, hash: string): SettingArea {
  if (path === "/settings") {
    if (hash === "#meldungen") return strategy.find(item => item.id === "notifications")!;
    if (hash === "#assessment-weights") return strategy[0];
    return [...personal, ...strategy].find(item => item.href === path + hash) ?? personal[0];
  }
  return administration.find(item => item.href === path) ?? administration[0];
}
