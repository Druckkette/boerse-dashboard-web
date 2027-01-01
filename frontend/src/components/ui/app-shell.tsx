"use client";

import { StudioShell } from "@/components/studio/shell";
import { MemberMenu } from "@/components/member";
import * as JournalNav from "./journal-navigation";
import { useProductUi, UiModeSwitch,useUiMode } from "./ui-mode-provider";
import { ProductSidebar, ProductBottomNav } from "./product-navigation";
import clsx from "clsx";
import journalShell from "./journal-shell.module.css";
import { useBetaMode } from "@/components/beta-mode-provider";
import {
  BriefcaseBusiness,
  ChartCandlestick,
  Gauge,
  Home,
  LineChart,
  Layers3,
  NotebookPen,
  Search,
  Settings, SlidersHorizontal,
  Shield,
  TrendingUp
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode, useEffect, useRef } from "react";
import { QuickStart } from "./quick-start";
import { HeaderTools } from "@/components/ui/header-tools";
import journal from "@/features/market/market-journal.module.css";

const navItems = [
  { href: "/", label: "Startseite", icon: Home, exact: true },
  { href: "/market", label: "Marktübersicht", icon: Gauge },
  { href: "/sectors", label: "Sektoren", icon: Shield },
  { href: "/industry-groups", label: "Branchen", icon: Layers3 },
  { href: "/stocks", label: "Aktien", icon: Search },
  { href: "/chart-analysis", label: "Chartanalyse", icon: ChartCandlestick },
  { href: "/portfolio", label: "Portfolio", icon: BriefcaseBusiness, exact: true },
  { href: "/workspace", label: "Watchlists & Pläne", icon: NotebookPen },
  { href: "/alerts", label: "Alarmzentrale", icon: Shield },
  { href: "/calendar", label: "Kalender", icon: Gauge },
  { href: "/portfolio/performance", label: "Performance", icon: LineChart },
  { href: "/portfolio/accounts", label: "Weitere Depots", icon: BriefcaseBusiness },
  { href: "/portfolio/buy-strength", label: "Stärke nach Kauf", icon: TrendingUp },
  { href: "/trade-journal", label: "Handelstagebuch", icon: NotebookPen },
  { href: "/sell-monitor", label: "Verkaufsmonitor", icon: ChartCandlestick },
  { href: "/research", label: "Forschung", icon: LineChart },
  { href: "/glossary", label: "Glossar", icon: NotebookPen },
  { href: "/settings", label: "Einstellungen", icon: Settings }
];

const betaNavItems = [...navItems.filter(item => ["/", "/market", "/sectors", "/industry-groups", "/stocks", "/chart-analysis", "/glossary"].includes(item.href)), { href: "/sell-check", label: "Aktie frei prüfen", icon: ChartCandlestick }];
const hiddenPageLabels = [
  { href: "/setup", label: "Setup" },
  { href: "/jobs", label: "Meine Aufträge" },
  { href: "/portfolio/imports", label: "TR-Import" }
];

const routesWithContentHeading = ["/chart-analysis", "/industry-groups", "/research", "/trade-journal", "/glossary"];

const pageDescriptions: Record<string, string> = {
  "/glossary": "Begriffe, Kennzahlen und Kriterien verständlich erklärt.",
  "/workspace": "Aktien beobachten, Einstiege planen und Entscheidungen nachvollziehen.",
  "/alerts": "Alarmregeln, Ruhezeiten und Meldungsverlauf verwalten.",
  "/calendar": "Quartalszahlen, Unternehmensereignisse und eigene Termine.",
  "/portfolio/performance": "Rendite, Cashflows, Rückgänge und Benchmark vergleichen.",
  "/portfolio/accounts": "Zusätzliche Depots mit eigenen Buchungen und Bewertungen.",
  "/": "Marktlage, Depot, Earnings und Recherche an einem Ort.",
  "/market": "Marktampel, Marktbreite und Frühwarnzeichen in einer ruhigen Übersicht.",
  "/sectors": "Sektorrotation und relative Stärke nach Tages- oder Wochenansicht.",
  "/industry-groups": "Industry-Group-RS, Rangdynamik und die stärksten Aktien innerhalb jeder Gruppe.",
  "/stocks": "Aktien suchen, bewerten und technische sowie fundamentale Signale prüfen.",
  "/chart-analysis": "Basismuster aus Kapitel 4.2 erkennen und im Chart prüfen.",
  "/portfolio": "Depot, Risiko, Stopps und Positionsgrößen im Blick behalten.",
  "/portfolio/imports": "Trade-Republic-Export hochladen, Wertpapiere automatisch zuordnen und Depot aktualisieren.",
  "/portfolio/buy-strength": "Frische Käufe systematisch gegen die Stärke-nach-Kauf-Regeln prüfen.",
  "/trade-journal": "Kauf- und Verkaufsentscheidungen dokumentieren und später auswerten.",
  "/sell-monitor": "Verkaufsregeln, Tranchensignale und Positionszustand kontrollieren.",
  "/jobs": "Aufträge für dein Konto starten und ihren Fortschritt prüfen.",
  "/research": "Archivierte Auswertungen der Aktienauswahl und Verkaufsregeln mit ihren Grenzen.",
  "/settings": "Strategie, Risiko, Überwachung und Datenquellen konfigurieren."
};

function isActive(pathname: string, href: string, exact = false) {
  if (href === "/") return pathname === "/";
  if (exact) return pathname === href;
  return pathname.startsWith(href);
}

export function AppShell({ children }: { children: ReactNode }) {
  const product = useProductUi();
  const mode=useUiMode().mode;
  const modern=mode==="product";
  const headerRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const element = headerRef.current;
    if (!element) return;
    const observer = new ResizeObserver(() => document.documentElement.style.setProperty("--app-header-height", `${element.getBoundingClientRect().height}px`));
    observer.observe(element);
    return () => observer.disconnect();
  }, [product,mode]);
  const beta = useBetaMode();
  const pathname = usePathname();
  if(pathname==="/admin" || pathname.startsWith("/admin/")) return <>{children}</>;
  if(mode==="studio" && !beta) return <StudioShell>{children}</StudioShell>;
  const stocksPage = pathname === "/stocks" || pathname.startsWith("/stocks/");
  const workArea = product && pathname !== "/" && pathname !== "/market" && pathname !== "/portfolio" && !stocksPage;
  const journalHeader = product || pathname === "/market";
  const PageHeading = workArea && !routesWithContentHeading.some(route => isActive(pathname, route))
    && !pathname.startsWith("/portfolio/buy-strength/") && !pathname.startsWith("/sell-monitor/") ? "h1" : "div";
  const currentPageLabel = pathname === "/market" ? "Markt"
    : pathname === "/" && journalHeader ? "Übersicht" : pathname === "/portfolio" && journalHeader ? "Depot" : pathname === "/sell-check" ? "Aktie frei prüfen" : pageLabel(pathname);
  const currentPageDescription = beta && pathname === "/" ? "Marktlage, führende Branchen und aktuelle Aktienbewertungen."
    : pathname === "/sell-check" ? "Verkaufssignale mit deinem frei gewählten Einstieg prüfen."
    : pageDescription(pathname);

  return (
    <div className={clsx(product ? "product-shell min-h-screen lg:grid lg:grid-cols-[232px_minmax(0,1fr)]" : "min-h-screen lg:grid lg:grid-cols-[268px_1fr]", product && journalShell.shell, modern && journalShell.modern, modern && "modern-shell")}>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:bg-white focus:p-3">Zum Inhalt</a>
      {product ? modern ? <ProductSidebar /> : <JournalNav.ProductSidebar/> : <aside className="border-b border-[#e3e8ef] bg-white lg:sticky lg:top-0 lg:h-screen lg:border-b-0 lg:border-r">
        <div className="flex min-h-16 items-center gap-2.5 px-4">
          <div className="flex size-9 items-center justify-center rounded-[10px] bg-[#0f766e] text-white shadow-[0_6px_16px_rgba(15,118,110,0.18)]">
            <LineChart size={18} strokeWidth={2.2} />
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-[#172033]">Börse ohne Bauchgefühl</div>
            <div className="mt-0.5 text-[11px] font-medium text-[#687386]">{beta ? "Beta · Markt- und Aktienanalyse" : "Regelbasiert. Ruhig. Verständlich."}</div>
          </div>
        </div>
        <label className="block px-4 pb-3 text-xs font-medium text-[#687386] lg:hidden">Bereich öffnen
          <select aria-label="Bereich öffnen" className="input-dark mt-1" value={(beta ? betaNavItems : navItems).find(item => isActive(pathname, item.href, item.exact))?.href ?? ""} onChange={event => { window.location.assign(event.target.value); }}>
            <option value="" disabled>Bereich auswählen</option>{(beta ? betaNavItems : navItems).map(item => <option key={item.href} value={item.href}>{item.label}</option>)}
          </select>
        </label>
        <nav aria-label="Hauptnavigation" className="hidden px-3 pb-3 lg:block lg:space-y-1 lg:overflow-visible lg:pb-0">
          {(beta ? betaNavItems : navItems).map((item) => {
            const Icon = item.icon;
            const active = isActive(pathname, item.href, item.exact);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={clsx(
                  "group flex min-w-fit items-center gap-2.5 rounded-[10px] px-2.5 py-2 text-sm font-medium transition",
                  active
                    ? "bg-[#e8f4f2] text-[#0f766e]"
                    : "text-[#687386] hover:bg-[#f3f6f8] hover:text-[#172033]"
                )}
              >
                <span
                  className={clsx(
                    "grid size-7 shrink-0 place-items-center rounded-lg border transition",
                    active
                      ? "border-[#c8e2dd] bg-white text-[#0f766e]"
                      : "border-transparent bg-[#f5f7f9] text-[#687386] group-hover:text-[#172033]"
                  )}
                >
                  <Icon size={15} />
                </span>
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>}
      <main id="main-content" tabIndex={-1} className="min-w-0">
        <header ref={headerRef} className={clsx(pathname === "/portfolio/imports" ? "relative lg:sticky" : "sticky", "top-0 z-10 px-4 py-3 md:px-6",
          journalHeader ? [journal.journal, journal.masthead] : "border-b border-[#e3e8ef] bg-white/92 backdrop-blur")}>
          <div className="mx-auto flex max-w-[1680px] flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
            <div className="shell-page-heading min-w-0">
              <PageHeading className={journalHeader ? journal.mastheadTitle : "text-xl font-semibold text-[#172033]"}>{currentPageLabel}</PageHeading>
              <p className={clsx("mt-0.5 max-w-3xl text-xs leading-5 sm:text-sm", journalHeader ? journal.muted : "text-[#687386]")}>{currentPageDescription}</p>
            </div>
            <div className="shell-tools flex flex-wrap items-center gap-2">{!modern && <UiModeSwitch />}
              <HeaderTools compact={product} showSearch={!product || pathname !== "/stocks"} />
              <MemberMenu/>
              {modern && <QuickStart key={pathname}/> }
              {modern && <details className="display-settings" key={pathname}
                onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false; }}
                onKeyDown={event => {
                  if (event.key === "Escape") {
                    event.currentTarget.open = false;
                    event.currentTarget.querySelector("summary")?.focus();
                  }
                }}>
                <summary aria-label="Darstellung ändern" title="Darstellung ändern"><SlidersHorizontal size={18}/></summary>
                <div><UiModeSwitch /></div>
              </details>}</div>
          </div>
        </header>
        <div className={clsx("mx-auto max-w-[1680px] px-4 py-4 md:px-6 md:py-5", workArea && journalShell.workArea)}>{children}</div>
      </main>
      {product && (modern ? <ProductBottomNav /> : <JournalNav.ProductBottomNav/>)}
    </div>
  );
}

function pageLabel(pathname: string) {
  const hiddenMatch = [...hiddenPageLabels]
    .sort((left, right) => right.href.length - left.href.length)
    .find((item) => pathname.startsWith(item.href));
  if (hiddenMatch) return hiddenMatch.label;
  const match = [...navItems]
    .sort((left, right) => right.href.length - left.href.length)
    .find((item) => isActive(pathname, item.href, item.exact));
  if (match) return match.label;
  if (pathname === "/") return "Startseite";
  return "Workspace";
}

function pageDescription(pathname: string) {
  const match = Object.entries(pageDescriptions)
    .sort((left, right) => right[0].length - left[0].length)
    .find(([href]) => pathname.startsWith(href));
  return match?.[1] ?? "Regelbasierter Überblick über Markt, Portfolio und Entscheidungen.";
}
