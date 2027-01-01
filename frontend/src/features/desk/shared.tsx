"use client";
import { GlossaryLabel } from "@/components/ui/explanation";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cloneElement,
  isValidElement,
  useId,
  type ReactElement,
  type ReactNode,
} from "react";
import { deskApi, type DeskState } from "@/lib/desk";
import { useBetaMode } from "@/components/beta-mode-provider";
import { useProductUi } from "@/components/ui/ui-mode-provider";
import styles from "@/components/ui/journal-shell.module.css";
import helpStyles from "./field-help.module.css";

const deskLinks = [
  ["/workspace", "Watchlists & Pläne"],
  ["/alerts", "Alarmzentrale"],
  ["/calendar", "Kalender"],
  ["/portfolio/performance", "Performance"],
  ["/portfolio/accounts", "Weitere Depots"],
] as const;

export function useDesk() {
  const beta = useBetaMode();
  return useQuery({
    queryKey: ["desk"],
    queryFn: deskApi.state,
    enabled: !beta,
    staleTime: 30_000,
  });
}
export function useDeskChange<T>(operation: (value: T) => Promise<DeskState>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: operation,
    onSuccess: async (value) => {
      client.setQueryData(["desk"], value);
      await Promise.all([
        client.invalidateQueries({ queryKey: ["workspace"] }),
        client.invalidateQueries({ queryKey: ["home-dashboard"] }),
        client.invalidateQueries({ queryKey: ["desk-calendar"] }),
        client.invalidateQueries({ queryKey: ["desk-account"] }),
      ]);
    },
    onError: () => {
      void client.invalidateQueries({ queryKey: ["desk"] });
    },
  });
}
export function DeskLinks() {
  const pathname = usePathname();
  const product = useProductUi();
  return (
    <nav aria-label="Arbeitsbereich" className={product ? styles.deskNav : "flex flex-wrap gap-2 text-sm"}>
      {deskLinks.map(([href, label]) => <Link key={href} href={href} className={product ? undefined : "app-button"} aria-current={pathname === href ? "page" : undefined}>{label}</Link>)}
    </nav>
  );
}
export function Panel({
  title,
  children,
  id,
}: {
  title: string;
  children: ReactNode;
  id?: string;
}) {
  return (
    <section id={id} className={`${styles.deskPanel} dashboard-section space-y-4 scroll-mt-32`}>
      <h2 className="text-lg font-semibold"><GlossaryLabel text={title} /></h2>
      {children}
    </section>
  );
}
export function Failure({ error }: { error: unknown }) {
  return error ? (
    <p
      role="alert"
      className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
    >
      {error instanceof Error
        ? error.message
        : "Die Aktion konnte nicht abgeschlossen werden."}
    </p>
  ) : null;
}
export function Field({
  label,
  help,
  children,
}: {
  label: string;
  help?: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className={`grid min-w-0 gap-1 text-sm${help ? ` ${helpStyles.anchor}` : ""}`}>
      <label htmlFor={id}><GlossaryLabel text={label} explanation={help} /></label>
      {isValidElement(children)
        ? cloneElement(children as ReactElement<{ id: string }>, { id })
        : children}
    </div>
  );
}
export function Metric({ label, value, help }: { label: string; value: string; help?: string }) {
  return (
    <div className={`${styles.deskMetric} rounded-xl border border-[#e3e8ef] bg-white p-4${help ? ` ${helpStyles.anchor}` : ""}`}>
      <p className="text-sm text-[#526174]"><GlossaryLabel text={label} explanation={help} /></p>
      <p className="mt-2 break-words text-xl font-semibold tabular-nums">
        {value}
      </p>
    </div>
  );
}
export function DateStatus({
  asOf,
  limited = false,
  children,
}: {
  asOf?: string;
  limited?: boolean;
  children?: ReactNode;
}) {
  return (
    <p className={`text-sm ${limited ? "text-amber-800" : "text-[#526174]"}`}>
      Daten bis {asOf || "unbekannt"} · Tagesdaten ·{" "}
      {limited ? "eingeschränkt" : "gespeicherter Stand"}
      {children && <> · {children}</>}
    </p>
  );
}
