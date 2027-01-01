"use client";

import {
  Activity,
  createContext,
  useContext,
  useState,
  useRef,
  useEffect,
  type ReactNode,
} from "react";
import { Badge } from "./badge";
import { Sidebar } from "./navigation";
import {
  defaultOrder,
  ModuleEditor,
  normalizeOrder,
  type ModuleKey,
} from "./modules";
import { Mark } from "./brand";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ArrowRight,
  Bell,
  Globe2,
  LayoutDashboard,
  ChartNoAxesCombined,
  ChevronRight,
  Ellipsis,
  Eye,
  EyeOff,
  LogOut,
  Moon,
  Search,
  Settings2,
  Sun,
  WalletCards,
  X,
} from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { useMember, logout } from "@/components/member";
import { storageKey } from "@/lib/member-storage";
import legacy from "@/components/ui/journal-shell.module.css";

const groups = [
  [["/", "Übersicht"]],
  [
    ["/portfolio", "Depot"],
    ["/portfolio/accounts", "Weitere Depots"],
    ["/portfolio/performance", "Performance"],
    ["/portfolio/buy-strength", "Stärke nach Kauf"],
    ["/portfolio/imports", "Depot importieren"],
    ["/sell-monitor", "Verkaufsmonitor"],
  ],
  [
    ["/workspace", "Watchlist"],
    ["/workspace#einstieg", "Einstieg planen"],
    ["/calendar", "Kalender"],
    ["/alerts", "Alarmzentrale"],
  ],
  [
    ["/stocks", "Aktien"],
    ["/chart-analysis", "Chartanalyse"],
    ["/sell-check", "Aktie frei prüfen"],
    ["/research", "Forschung"],
    ["/glossary", "Glossar"],
  ],
  [
    ["/market", "Markt"],
    ["/sectors", "Sektoren"],
    ["/industry-groups", "Branchen"],
  ],
  [["/trade-journal", "Journal"]],
  [
    ["/settings", "Einstellungen"],
    ["/jobs", "Meine Aufträge"],
  ],
];
const navigation = [groups[0],groups[4],groups[1],groups[3],groups[2],groups[5],groups[6]];
const pages = navigation.flat();
const toggles = {
  dark: false,
  hidden: false,
  compact: false,
  collapsed: false,
  balance: true,
  focus: true,
  markets: true,
  positions: true,
  sections: true,
};
type Choice = keyof typeof toggles;
type Panel = "layout" | "search" | "menu" | "preferences" | "setup" | null;
const Context = createContext({
  prefs: toggles,
  order: defaultOrder,
  move: (_key: ModuleKey, _to: number) => { void _key; void _to; },
  reset: () => {},
  toggle: (_key: Choice) => { void _key; },
  open: (_id: Panel) => { void _id; },
});
export const useStudioOptions = () => useContext(Context);
export function Overlay({
  title,
  close,
  children,
  locked = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  locked?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <div className="fin">
      <dialog
        ref={ref}
        aria-label={title}
        onCancel={(e) => {
          e.preventDefault();
          if (!locked) close();
        }}
        onClick={(e) => {
          if (e.target !== ref.current || locked) return;
          const r = e.currentTarget.getBoundingClientRect();
          if (
            e.clientX < r.left ||
            e.clientX > r.right ||
            e.clientY < r.top ||
            e.clientY > r.bottom
          )
            close();
        }}
      >
        <div className="between">
          <h2>{title}</h2>
          <button
            className="icon"
            aria-label="Schließen"
            disabled={locked}
            onClick={close}
          >
            <X size={19} />
          </button>
        </div>
        {children}
      </dialog>
    </div>
  );
}
function Finder({ close }: { close: () => void }) {
  const [value, set] = useState(""),
    [query, search] = useState(""),
    [active, select] = useState(0);
  const router = useRouter(),
    client = useQueryClient(),
    current = useRef("");
  const term = value.trim().toLowerCase();
  useEffect(() => {
    const t = setTimeout(() => search(term), 175);
    return () => clearTimeout(t);
  }, [term]);
  const req = useQuery({
    queryKey: ["global-stock-search", query],
    queryFn: () => api.stockSearch(query),
    enabled: !!query && term === query,
    staleTime: 60000,
  });
  const tools = pages.filter(([href, name]) =>
    term
      ? name.toLowerCase().includes(term)
      : [
          "/portfolio",
          "/workspace",
          "/stocks",
          "/market",
          "/settings",
          "/calendar",
        ].includes(href),
  );
  const matches = term && term === query ? (req.data?.rows ?? []) : [];
  const hits = matches.map((r) => [
    "/stocks/" + encodeURIComponent(r.ticker),
    r.ticker +
      (r.name && r.ticker !== r.name
        ? " · " + r.name
        : r.exchange
          ? " · " + r.exchange
          : ""),
  ]);
  const list = [...hits, ...tools];
  const index = Math.max(0, Math.min(active, list.length - 1));
  useEffect(() => {
    document
      .getElementById("found" + index)
      ?.scrollIntoView({ block: "nearest" });
  }, [index]);
  return (
    <>
      <input
        autoFocus
        aria-label="Aktien und Funktionen suchen"
        placeholder="Aktie, Kürzel oder Funktion"
        value={value}
        role="combobox"
        aria-controls="found"
        aria-expanded="true"
        aria-activedescendant={list.length ? "found" + index : undefined}
        onChange={(e) => {
          current.current = e.target.value.trim().toLowerCase();
          set(e.target.value);
          select(0);
        }}
        onKeyDown={async (e) => {
          if (["ArrowDown", "ArrowUp"].includes(e.key)) {
            e.preventDefault();
            select(
              Math.max(
                0,
                Math.min(
                  list.length - 1,
                  index + (e.key === "ArrowDown" ? 1 : -1),
                ),
              ),
            );
          }
          if (e.key === "Enter" && !e.nativeEvent.isComposing) {
            e.preventDefault();
            const field = e.currentTarget;
            let href = list[index]?.[0];
            if (term && (!href || query !== term || req.isFetching)) {
              const data = await client
                .fetchQuery({
                  queryKey: ["global-stock-search", term],
                  queryFn: () => api.stockSearch(term),
                  staleTime: 60000,
                })
                .catch(() => undefined);
              if (!field.isConnected || current.current !== term) return;
              const match =
                data?.rows.find((r) => r.ticker.toLowerCase() === term) ??
                data?.rows[0];
              if (match) href = "/stocks/" + encodeURIComponent(match.ticker);
              else if (!href && /^[a-z0-9][a-z0-9.^=-]{0,15}$/i.test(term))
                href = "/stocks/" + encodeURIComponent(term.toUpperCase());
            }
            if (href) {
              close();
              router.push(href);
            }
          }
        }}
      />
      <div id="found" role="listbox" className="finder">
        {list.map(([href, name], i) => (
          <Link
            onClick={close}
            key={href}
            href={href}
            role="option"
            aria-selected={i === index}
            id={"found" + i}
            className="name"
          >
            {i < hits.length && <Badge ticker={matches[i].ticker} />}
            <span>{name}</span>
            <ArrowRight size={16} />
          </Link>
        ))}
      </div>
      {term && (
        <p role="status" className="sub">
          {query !== term || req.isFetching
            ? "Suche läuft …"
            : req.isError
              ? "Aktien konnten nicht geladen werden."
              : !list.length
                ? "Kein Treffer. Prüfe das Kürzel."
                : ""}
        </p>
      )}
    </>
  );
}
function LayoutOptions() {
  const { prefs, toggle, order, move, reset } = useStudioOptions();
  return (
    <>
      <ModuleEditor
        order={order}
        visible={prefs}
        move={move}
        toggle={toggle}
        reset={reset}
      />
      <p className="sub">
        Die Auswahl wird für dieses Konto in diesem Browser gespeichert.
      </p>
    </>
  );
}
export function StudioPreferences({
  showModules = true,
}: { showModules?: boolean } = {}) {
  const { prefs, toggle } = useStudioOptions();
  const choices: [Choice, string][] = [
    ["dark", "Dunkles Design"],
    ["compact", "Kompakte Tabellen"],
    ["hidden", "Depotbeträge ausblenden"],
  ];
  return (
    <div className="fin">
      {choices.map(([key, label]) => (
        <button
          key={key}
          type="button"
          className="pref"
          role="switch"
          aria-checked={prefs[key]}
          onClick={() => toggle(key)}
        >
          {label}
          <i />
        </button>
      ))}
      {showModules && <LayoutOptions />}
    </div>
  );
}
export function StudioShell({ children }: { children: ReactNode }) {
  const path = usePathname(),
    member = useMember(),
    [panel, open] = useState<Panel>(null);
  const [order, setOrder] = useState(defaultOrder);
  function move(key: ModuleKey, to: number) {
    setOrder((prev) => {
      const next = prev.filter((k) => k !== key);
      next.splice(to, 0, key);
      return next;
    });
  }
  function reset() {
    setOrder(defaultOrder);
    update((prev) => ({
      ...prev,
      markets: true,
      balance: true,
      focus: true,
      positions: true,
      sections: true,
    }));
  }
  const [prefs, update] = useState(toggles),
    [ready, init] = useState(false);
  const close = () => open(null);
  const toggle = (key: Choice) => update((p) => ({ ...p, [key]: !p[key] }));
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
    try {
      const saved = JSON.parse(
        localStorage.getItem(storageKey("studio-v1")) || "{}",
      );
      const next = { ...toggles };
      for (const key of Object.keys(toggles) as Choice[]) {
        if (typeof saved?.[key] === "boolean") next[key] = saved[key];
      }
      if (!defaultOrder.some((key) => next[key])) next.balance = true;
      update(next);
      setOrder(normalizeOrder(saved?.order));
    } catch {}
    init(true);
    });
    const keys = (event: KeyboardEvent) => {
      if (
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        event.preventDefault();
        open("search");
      }
    };
    window.addEventListener("keydown", keys, true);
    return () => {cancelAnimationFrame(frame); window.removeEventListener("keydown", keys, true);};
  }, []);
  useEffect(() => {
    if (!ready) return;
    document.documentElement.dataset.dark = String(prefs.dark);
    try {
      localStorage.setItem(
        storageKey("studio-v1"),
        JSON.stringify({ ...prefs, order }),
      );
    } catch {}
    return () => {
      delete document.documentElement.dataset.dark;
    };
  }, [prefs, ready, order]);
  const [openedPath, setOpenedPath] = useState(path);
  if(openedPath !== path) { setOpenedPath(path); open(null); }
  const group = navigation.findIndex((rows) =>
    rows.some(([href]) => path === href || path.startsWith(href + "/")),
  );
  const title = pages.find(([href]) => href === path)?.[1];
  const initials = member?.name
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => s[0])
    .join("")
    .toUpperCase();
  const mainLinks = navigation.slice(0, 4);
  const selected = mainLinks.findIndex(([[href]]) => path === href || path.startsWith(href + "/"));
  const links = mainLinks.map((rows, i) => {
    const [href, name] = rows[0];
    const Glyph = [LayoutDashboard, Globe2, WalletCards, ChartNoAxesCombined][i];
    return (
      <Link
        key={href}
        href={href}
        className={selected === i ? "active" : ""}
        aria-current={path === href ? "page" : undefined}
      >
        {Glyph && <Glyph className="mobile" size={19} />}
        {name}
      </Link>
    );
  });
  const showTitle =
    title &&
    ![
      "/",
      "/portfolio",
      "/market",
      "/stocks",
      "/workspace",
      "/trade-journal",
      "/research",
      "/glossary",
      "/industry-groups",
      "/chart-analysis",
      "/portfolio/buy-strength",
    ].includes(path);
  const restricted =
    prefs.hidden &&
    /^\/(portfolio\/|sell-monitor|trade-journal|calendar|alerts|workspace|research|sell-check)/.test(
      path,
    );
  return (
    <Context.Provider value={{ prefs, toggle, open, order, move, reset }}>
      <div
        className={legacy.shell + " studio"}
        data-compact={prefs.compact}
        data-collapsed={prefs.collapsed}
      >
        <a className="sr-only focus:not-sr-only" href="#main-content">
          Zum Inhalt
        </a>
        <Sidebar
          collapsed={prefs.collapsed}
          toggle={() => toggle("collapsed")}
          more={() => open("menu")}
        />
        <div className="fin mast">
          <header>
            <div className="wrap">
              <Link href="/" className="brand">
                <Mark />
                <span>
                  Börse ohne
                  <br />
                  Bauchgefühl
                </span>
              </Link>
              <nav aria-label="Hauptnavigation">
                {links}
                <button
                  className={selected < 0 ? "active more" : "more"}
                  onClick={() => open("menu")}
                  aria-label="Alle Bereiche"
                >
                  <Ellipsis size={19} />
                  <span>Mehr</span>
                </button>
              </nav>
              <div className="pageTrail">
                {path.startsWith("/stocks/") ? (
                  <>
                    <Link href="/stocks">Aktienanalyse</Link>
                    <ChevronRight size={15} />
                    <b>{path.split("/")[2]}</b>
                  </>
                ) : (
                  <b>
                    {title || (group >= 0 ? navigation[group][0][1] : "Übersicht")}
                  </b>
                )}
              </div>
              <div className="toolbar">
                <button
                  className="search"
                  onClick={() => open("search")}
                  aria-label="Aktie suchen"
                  aria-keyshortcuts="Meta+k Control+k"
                >
                  <Search size={17} />
                  <span>Aktie suchen</span>
                  <kbd>⌘ K</kbd>
                </button>
                <Link
                  href="/alerts"
                  className="icon desktop"
                  aria-label="Alarmzentrale"
                >
                  <Bell size={18} />
                </Link>
                <button
                  className="icon"
                  onClick={() => toggle("dark")}
                  aria-label={prefs.dark ? "Helles Design" : "Dunkles Design"}
                >
                  {prefs.dark ? <Sun size={18} /> : <Moon size={18} />}
                </button>
                <button
                  className="profile"
                  aria-label="Konto und Darstellung"
                  onClick={() => open("preferences")}
                >
                  {initials || <Settings2 size={18} />}
                </button>
              </div>
            </div>
            <button type="button" className="mobile-stock-search" aria-haspopup="dialog" onClick={() => open("search")}>
              <Search size={17} aria-hidden="true" />
              Aktie suchen · Ticker oder Unternehmen
            </button>
          </header>
        </div>
        <main id="main-content" className="studioPage" tabIndex={-1}>
          {ready && prefs.hidden && (
            <div className="fin">
              <button className="privacy" onClick={() => toggle("hidden")}>
                <EyeOff size={16} />
                Depotbeträge verborgen · Einblenden
              </button>
            </div>
          )}
          {showTitle && <h1 className="pageTitle">{title}</h1>}
          {!ready ? (
            <div aria-busy="true" />
          ) : (
            <>
              {restricted && (
                <div className="fin">
                  <div className="empty">
                    <p>Dieser Bereich enthält persönliche Finanzdaten.</p>
                    <button
                      className="secondary"
                      onClick={() => toggle("hidden")}
                    >
                      <Eye size={16} />
                      Beträge einblenden
                    </button>
                  </div>
                </div>
              )}
              <Activity mode={restricted ? "hidden" : "visible"}>
                {children}
              </Activity>
            </>
          )}
          <div className="fin">
            <footer>
              <span>Börse ohne Bauchgefühl</span>
              <button className="link" onClick={() => open("menu")}>
                Alle Bereiche <ArrowRight size={15} />
              </button>
            </footer>
          </div>
        </main>
        {panel && (
          <Overlay
            key={panel}
            title={
              {
                layout: "Übersicht anpassen",
                search: "Suchen",
                preferences: member?.name || "Darstellung",
                menu: "Alle Bereiche",
                setup: "Erste Schritte",
              }[panel]
            }
            close={close}
          >
            {panel === "search" ? (
              <Finder close={close} />
            ) : panel === "layout" ? (
              <>
                <LayoutOptions />
                <div className="layoutDone">
                  <button type="button" className="primary" onClick={close}>
                    Fertig
                  </button>
                </div>
              </>
            ) : panel === "menu" ? (
              <div className="directory">
                {navigation.map((rows) => (
                  <div key={rows[0][0]}>
                    {rows.map(([link, label]) => (
                      <Link
                        className={link === path ? "up" : ""}
                        key={link}
                        href={link}
                        onClick={close}
                      >
                        {label}
                      </Link>
                    ))}
                  </div>
                ))}
              </div>
            ) : panel === "setup" ? (
              <>
                {[
                  [
                    "/portfolio/imports",
                    "1. Depot importieren",
                    "Positionsliste oder Trade-Republic-Export zuerst prüfen.",
                  ],
                  [
                    "/portfolio#position-erfassen",
                    "Alternativ manuell starten",
                    "Positionen und Guthaben selbst erfassen.",
                  ],
                  [
                    "/workspace",
                    "2. Watchlist aufbauen",
                    "Aktien beobachten und Einstiege planen.",
                  ],
                  [
                    "/alerts",
                    "3. Alarme einrichten",
                    "Eigene Regeln und Ruhezeiten festlegen.",
                  ],
                ].map(([href, name, desc]) => (
                  <Link key={href} href={href} className="task" onClick={close}>
                    <span>
                      <b>{name}</b>
                      <small>{desc}</small>
                    </span>
                    <ChevronRight size={16} />
                  </Link>
                ))}
              </>
            ) : (
              <>
                {member && <p className="sub">{member.email}</p>}
                <StudioPreferences showModules={false} />
                <div className="profileLinks">
                  <button onClick={() => open("layout")}>
                    Übersicht anpassen <ChevronRight size={16} />
                  </button>
                  <Link href="/settings" onClick={close}>
                    Einstellungen & Konto <ChevronRight size={16} />
                  </Link>
                  {member?.is_admin && <Link href="/admin" onClick={close}>Verwaltung <ChevronRight size={16}/></Link>}
                  <button onClick={() => open("setup")}>
                    Erste Schritte <ChevronRight size={16} />
                  </button>
                  <button onClick={() => open("menu")}>
                    Alle Bereiche <ChevronRight size={16} />
                  </button>
                  {member && (
                    <button onClick={() => void logout()}>
                      <LogOut size={16} />
                      Abmelden
                    </button>
                  )}
                </div>
              </>
            )}
          </Overlay>
        )}
      </div>
    </Context.Provider>
  );
}
