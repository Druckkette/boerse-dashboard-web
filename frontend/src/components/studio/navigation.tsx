import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  WalletCards,
  Bookmark,
  CalendarDays,
  ChartNoAxesCombined,
  Globe2,
  NotebookPen,
  ChartCandlestick,
  ShieldCheck,
  Settings2,
  Ellipsis,
  PanelLeftClose,
  PanelLeftOpen,
  type LucideIcon,
} from "lucide-react";
import { Mark } from "./brand";

const groups: [string, [string, string, LucideIcon][]][] = [
  [
    "Arbeitsbereich",
    [
      ["/", "Übersicht", LayoutDashboard],
      ["/market", "Markt", Globe2],
      ["/portfolio", "Depot", WalletCards],
      ["/stocks", "Aktien", ChartNoAxesCombined],
      ["/workspace", "Watchlist", Bookmark],
      ["/calendar", "Kalender", CalendarDays],
    ],
  ],
  [
    "Analyse",
    [

      ["/chart-analysis", "Chartanalyse", ChartCandlestick],
      ["/sell-monitor", "Verkaufsmonitor", ShieldCheck],
      ["/trade-journal", "Journal", NotebookPen],
    ],
  ],
];

export function Sidebar({
  collapsed,
  toggle,
  more,
}: {
  collapsed: boolean;
  toggle: () => void;
  more: () => void;
}) {
  const path = usePathname();
  const action = collapsed
    ? "Seitenleiste ausklappen"
    : "Seitenleiste einklappen";
  function item(href: string, name: string, Icon: LucideIcon) {
    const active = path === href || path.startsWith(href + "/");
    return (
      <Link
        key={href}
        href={href}
        prefetch={false}
        aria-current={active ? "page" : undefined}
        aria-label={name}
        title={collapsed ? name : undefined}
      >
        <Icon size={18} />
        <span>{name}</span>
      </Link>
    );
  }
  return (
    <nav className="sideNav" aria-label="Seitennavigation">
      <Link href="/" className="sideBrand" aria-label="Börse ohne Bauchgefühl">
        <Mark />
        <span>
          Börse ohne
          <br />
          Bauchgefühl
        </span>
      </Link>
      <div className="sideScroll">
        {groups.map(([label, rows]) => (
          <div key={label} className="sideGroup">
            <p>{label}</p>
            {rows.map(([href, name, Icon]) => item(href, name, Icon))}
          </div>
        ))}
        <button
          type="button"
          aria-label="Alle Bereiche"
          title="Alle Bereiche"
          onClick={more}
        >
          <Ellipsis size={18} />
          <span>Alle Bereiche</span>
        </button>
      </div>
      <div className="sideEnd">
        {item("/settings", "Einstellungen", Settings2)}
        <button
          type="button"
          aria-label={action}
          aria-expanded={!collapsed}
          title={action}
          onClick={toggle}
        >
          {collapsed ? (
            <PanelLeftOpen size={18} />
          ) : (
            <PanelLeftClose size={18} />
          )}
          <span>Einklappen</span>
        </button>
      </div>
    </nav>
  );
}
