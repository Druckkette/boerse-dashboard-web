"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity, ArrowLeft, ArrowUpRight, Bell, ChartNoAxesCombined, ChevronDown, ClipboardList,
  Database, HardDrive, Gauge, KeyRound, ListChecks, Palette, Scale, Search, Server, ShieldCheck,
  SlidersHorizontal, Smartphone, Upload, UserRound, Users, X, type LucideIcon,
} from "lucide-react";
import { useMember } from "@/components/member";
import { useHasUiDraft } from "@/components/ui/ui-mode-provider";
import { currentArea, menuGroups, settingsHash, type SettingId } from "./settings-menu";
import styles from "./settings-frame.module.css";

const icons: Record<SettingId, LucideIcon> = {
  app: Smartphone, design: Palette, account: UserRound, keys: KeyRound, investment: ChartNoAxesCombined,
  risk: Scale, sell: SlidersHorizontal, monitor: Activity, notifications: Bell,
  system: Server, sources: Database, operations: HardDrive, setup: ListChecks, jobs: Gauge, users: Users,
  imports: Upload, tasks: ClipboardList,
};

export function useSettingsLocation() {
  const path = usePathname();
  // Only adopt history changes after the draft guard has accepted them.
  // Next can rerender during a traversal before popstate reaches this page.
  const [hash, setHash] = useState("");
  useEffect(() => {
    const sync = () => {
      const fragment = settingsHash(location.hash);
      if (fragment !== location.hash) history.replaceState(history.state, "", fragment);
      setHash(fragment);
    };
    sync();
    window.addEventListener("hashchange", sync);
    return () => {
      window.removeEventListener("hashchange", sync);
    };
  }, [path]);
  return { path, hash, area: currentArea(path, hash) };
}

export function SettingsFrame({ children }: { children: ReactNode }) {
  const member = useMember();
  const { path, hash, area } = useSettingsLocation();
  const central = path.startsWith("/admin");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const search = useRef<HTMLInputElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const draft = useHasUiDraft();
  const groups = menuGroups(Boolean(member?.is_admin), query);
  const ActiveIcon = icons[area.id];

  // Register before the router and section listeners. Window events can be
  // delivered in registration order even for listeners using capture.
  const historyGuard = useRef<((event: PopStateEvent) => void) | null>(null);
  useLayoutEffect(() => {
    function traverse(event: PopStateEvent) { historyGuard.current?.(event); }
    window.addEventListener("popstate", traverse, true);
    return () => window.removeEventListener("popstate", traverse, true);
  }, []);

  useLayoutEffect(() => {
    if (!draft) return;
    const previousUrl = location.href;
    const previousIndex = window.navigation?.currentEntry?.index;
    const question = "Ungespeicherte Änderungen verwerfen und den Bereich wechseln?";
    function leavesArea(next: URL) {
      return next.pathname !== path || (!central && (currentArea(path, next.hash).id !== area.id ||
        (next.hash === "#meldungen") !== (hash === "#meldungen")));
    }
    let allowedUrl = "";
    function protect(event: MouseEvent) {
      const link = event.target instanceof Element && event.target.closest("a");
      if (!link || link.target === "_blank" || event.metaKey || event.ctrlKey ||
          event.shiftKey || event.altKey || event.button !== 0 || event.defaultPrevented) return;
      const next = new URL(link.href, location.href);
      if (leavesArea(next) && !window.confirm(question)) {
        event.preventDefault();
        event.stopPropagation();
      } else {
        allowedUrl = next.href;
      }
    }
    function protectTraversal(event: NavigateEvent) {
      if (event.navigationType !== "traverse" || !event.destination.sameDocument ||
          !event.cancelable || !leavesArea(new URL(event.destination.url))) return;
      if (window.confirm(question)) allowedUrl = event.destination.url;
      else event.preventDefault();
    }
    // Same-document Back/Forward does not fire beforeunload. Keep React and the
    // Next router on the current form while undoing a declined history traversal.
    let restoring = false;
    function protectHistory(event: PopStateEvent) {
      if (restoring) {
        restoring = false;
        event.stopImmediatePropagation();
        return;
      }
      if (location.href === allowedUrl || !leavesArea(new URL(location.href)) || window.confirm(question)) return;
      event.stopImmediatePropagation();
      const index = window.navigation?.currentEntry?.index;
      if (index != null && previousIndex != null && index !== previousIndex) {
        restoring = true;
        history.go(previousIndex - index);
      } else {
        history.pushState(null, "", previousUrl);
      }
    }
    function protectHash(event: HashChangeEvent) {
      if (restoring) event.stopImmediatePropagation();
    }
    function warn(event: BeforeUnloadEvent) { event.preventDefault(); }
    document.addEventListener("click", protect, true);
    window.navigation?.addEventListener("navigate", protectTraversal);
    historyGuard.current = protectHistory;
    window.addEventListener("hashchange", protectHash, true);
    window.addEventListener("beforeunload", warn);
    return () => {
      document.removeEventListener("click", protect, true);
      window.navigation?.removeEventListener("navigate", protectTraversal);
      historyGuard.current = null;
      window.removeEventListener("hashchange", protectHash, true);
      window.removeEventListener("beforeunload", warn);
    };
  }, [area.id, central, draft, hash, path]);

  return <div className={styles.frame} data-central={central}>
    <nav className={styles.menu} aria-label="Einstellungsbereiche"
      onKeyDown={event => {
        if (event.key !== "Escape") return;
        if (query) { setQuery(""); search.current?.focus(); }
        else { setOpen(false); toggle.current?.focus(); }
      }}>
      <button type="button" className={styles.toggle} ref={toggle} aria-expanded={open}
        aria-controls="settings-list" onClick={() => setOpen(!open)}>
        <ActiveIcon size={18}/><span>{area.label}</span>
        <span className={styles.choose}>Bereich wählen</span><ChevronDown size={16}/>
      </button>
      <div id="settings-list" className={styles.list} data-open={open}>
        <div className={styles.search}>
          <Search size={16} aria-hidden="true"/>
          <input ref={search} type="text" placeholder="Einstellung suchen" aria-label="Einstellung suchen"
            value={query} onChange={event => setQuery(event.target.value)}
            onKeyDown={event => {
              if (event.key === "Enter" && groups.length === 1 && groups[0].items.length === 1)
                event.currentTarget.closest("nav")?.querySelector("a")?.click();
            }}/>
          {query && <button type="button" aria-label="Suche löschen" onClick={() => {
            setQuery(""); search.current?.focus();
          }}><X size={15}/></button>}
        </div>
        {groups.length === 0 && <p role="status" className={styles.empty}>Kein Bereich gefunden.</p>}
        {groups.map(group => <div key={group.label} className={styles.group}>
          <div className={styles.caption}>
            {group.label === "Administration" && <ShieldCheck size={14}/>}
            {group.label}
          </div>
          {group.items.map(item => {
            const Icon = icons[item.id];
            const active = area.id === item.id;
            return <Link key={item.id} href={item.href} prefetch={false}
              aria-current={active ? "page" : undefined}
              onNavigate={event => {
                setQuery("");
                setOpen(false);
                if (path === "/settings" && item.href.startsWith("/settings#")) {
                  event.preventDefault();
                  if (location.hash !== new URL(item.href, location.href).hash) {
                    history.pushState(null, "", item.href);
                    window.dispatchEvent(new HashChangeEvent("hashchange"));
                  }
                  window.scrollTo({top: 0, behavior: "instant"});
                  document.getElementById("settings-content")?.focus({ preventScroll: true });
                }
              }}>
              <Icon size={17} aria-hidden="true"/>{item.label}
              {(item.id === "imports" || item.id === "tasks") && <ArrowUpRight size={14}/>}
            </Link>;
          })}
        </div>)}
      </div>
    </nav>
    <div id="settings-content" tabIndex={-1} className={styles.content}>
      {central && <div className={styles.scope}>
        <ShieldCheck size={17}/><strong>Administration</strong>
        <span>Änderungen gelten für das gemeinsame Dashboard.</span>
        <Link href="/"><ArrowLeft size={15}/>Zum Dashboard</Link>
      </div>}
      {children}
    </div>
  </div>;
}
