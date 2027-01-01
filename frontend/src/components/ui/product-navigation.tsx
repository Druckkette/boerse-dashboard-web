"use client";

import { useEffect, useRef, useState } from "react";
import {
  BriefcaseBusiness,
  Gauge,
  Home, LayoutDashboard, ChevronDown, ShieldCheck,
  MoreHorizontal,
  Search,
  X,
  LineChart, Layers, Tag, CandlestickChart, BookOpen, Bell, CalendarDays, Wallet, Notebook, ArrowLeftRight, Settings, FlaskConical, Activity, Zap, Bookmark, type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useBetaMode } from "@/components/beta-mode-provider";

const extra = [["/sell-check", "Aktie frei prüfen"]];
const analysis = [
  ["/market", "Markt"],
  ["/sectors", "Sektoren"],
  ["/industry-groups", "Branchen"],
  ["/stocks", "Aktien"],
  ["/chart-analysis", "Chartanalyse"],
  ["/glossary", "Glossar"],
];
const portfolio = [
  ["/portfolio", "Depot"],
  ["/workspace", "Watchlists & Pläne"],
  ["/alerts", "Alarmzentrale"],
  ["/calendar", "Kalender"],
  ["/portfolio/performance", "Performance"],
  ["/portfolio/accounts", "Weitere Depots"],
  ["/portfolio/buy-strength", "Stärke nach Kauf"],
  ["/sell-monitor", "Verkaufsmonitor"],
  ["/trade-journal", "Handelstagebuch"],
  ["/portfolio/imports", "TR-Import"],
];
const administration = [
  ["/research", "Forschung"],
  ["/settings", "Einstellungen"],
  ["/jobs", "Meine Aufträge"],
];
const icons: Record<string,LucideIcon> = {
  "/":LayoutDashboard, "/sell-check":ShieldCheck, "/market":Activity, "/sectors":Layers, "/industry-groups":Tag, "/stocks":CandlestickChart, "/chart-analysis":LineChart, "/glossary":BookOpen,
  "/portfolio":Wallet, "/workspace":Bookmark, "/alerts":Bell, "/calendar":CalendarDays, "/portfolio/performance":LineChart, "/portfolio/accounts":BriefcaseBusiness,
  "/portfolio/buy-strength":Zap, "/sell-monitor":Bell, "/trade-journal":Notebook, "/portfolio/imports":ArrowLeftRight, "/research":FlaskConical, "/settings":Settings, "/jobs":Gauge
};
function NavIcon({href}:{href:string}) {
  const Icon=icons[href] ?? Gauge;
  return <Icon size={17} aria-hidden="true" className="mr-3 shrink-0"/>;
}
const active = (path: string, href: string) =>
  path === href ||
  (href !== "/" && href !== "/portfolio" && path.startsWith(`${href}/`));
export function ProductSidebar() {
  const beta = useBetaMode();
  const path = usePathname();
  const groups: [string, string[][]][] = beta
    ? [["Markt & Analyse", analysis], ["Prüfen", [["/sell-check", "Aktie frei prüfen"]]]]
    : [["Markt & Analyse", analysis], ["Mein Depot", portfolio.slice(0, 5)],
       ["Weitere Werkzeuge", [...portfolio.slice(5), ...extra]], ["Verwaltung", administration]];
  function item([href, label]: string[]) {
    return <Link key={href} href={href} aria-current={active(path, href) ? "page" : undefined}>
      <NavIcon href={href}/>{label}
    </Link>;
  }
  return <aside className="hidden lg:block">
    <Link href="/" className="product-brand">
      <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
        <path fill="currentColor" d="M2 21 10 13V32H2ZM14 13 22 5V24L14 32ZM26 6 34 1V16L26 24Z"/>
      </svg>
      <span>Börse ohne<br/>Bauchgefühl</span>
    </Link>
    <nav aria-label="Hauptnavigation">
      {item(["/", "Übersicht"])}
      {groups.map(([label, items]) => <details key={label}
        open={label !== "Weitere Werkzeuge" || items.some(([href]) => active(path, href))}>
        <summary>{label}<ChevronDown size={14} aria-hidden="true"/></summary>
        {items.map(item)}
      </details>)}
    </nav>
  </aside>;
}
export function ProductBottomNav() {
  const beta = useBetaMode();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (!open) { element?.close(); return; }
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    element?.showModal();
    return () => { element?.close(); document.body.style.overflow = overflow; };
  }, [open]);
  const items = beta
    ? ([
        ["/", "Übersicht", Home],
        ["/market", "Markt", Gauge],
        ["/stocks", "Aktien", Search],
        ["/sell-check", "Prüfen", BriefcaseBusiness],
      ] as const)
    : ([
        ["/", "Übersicht", Home],
        ["/market", "Markt", Gauge],
        ["/portfolio", "Depot", BriefcaseBusiness],
        ["/stocks", "Aktien", Search],
      ] as const);
  const more = beta
    ? analysis.filter(([href]) => href !== "/market" && href !== "/stocks")
    : [
        ...portfolio.filter(([href]) => href !== "/portfolio"),
        ...analysis.filter(
          ([href]) => href !== "/market" && href !== "/stocks",
        ),
        ...extra, ...administration,
      ];
  const currentItem = items.find(([href]) => path === href || (href !== "/" && path.startsWith(`${href}/`)))?.[0];
  const moreIsCurrent = !currentItem && more.some(([href]) => active(path, href));
  return (
    <>
      <nav
        aria-label="Mobile Hauptnavigation"
        className="product-bottom-nav fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-[#d8e1ea] bg-white/95 px-1 backdrop-blur lg:hidden"
      >
        {items.map(([href, label, Icon]) => (
          <Link
            key={href}
            href={href}
            aria-current={currentItem === href ? "page" : undefined}
            className="product-bottom-nav-item"
          >
            <span className="product-bottom-nav-icon"><Icon size={20} aria-hidden="true" /></span>
            <span>{label}</span>
          </Link>
        ))}
        <button
          type="button"
          aria-haspopup="dialog"
          aria-expanded={open}
          data-current={moreIsCurrent || undefined}
          className="product-bottom-nav-item"
          onClick={() => setOpen(true)}
        >
          <span className="product-bottom-nav-icon"><MoreHorizontal size={20} aria-hidden="true" /></span>
          <span>Mehr</span>
        </button>
      </nav>
      <dialog
        ref={dialog}
        aria-label="Weitere Bereiche"
        onCancel={() => setOpen(false)}
        className="product-dialog m-auto max-h-[85dvh] w-[min(480px,100vw)] overflow-y-auto rounded-2xl border border-[#e3e8ef] bg-white p-4 shadow-2xl backdrop:bg-slate-900/50"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Weitere Bereiche</h2>
          <button
            type="button"
            aria-label="Menü schließen"
            className="p-3"
            onClick={() => setOpen(false)}
          >
            <X size={20} />
          </button>
        </div>
        <nav aria-label="Weitere Navigation" className="grid gap-1">
          {more.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={active(path, href) ? "page" : undefined}
              className="product-more-link flex items-center rounded-lg px-3 py-3 text-sm hover:bg-[#e8f4f2]"
              onClick={() => setOpen(false)}
            >
              <NavIcon href={href}/>{label}
            </Link>
          ))}
        </nav>
      </dialog>
    </>
  );
}
