"use client";
import { AlpacaSettingsPanel, alpacaKeys } from "@/features/settings/alpaca-settings-panel";
import { GlossaryLabel } from "@/components/ui/explanation";


import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ChevronDown, Database, KeyRound, LockKeyhole, RotateCw, Save, ShieldAlert, TestTube2, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { useUiDraft } from "@/components/ui/ui-mode-provider";
import { StatusChip } from "@/components/ui/status-chip";
import { api } from "@/lib/api/client";
import type { DatabaseTarget, DatabaseTargetResponse, RuntimeConfigItem, RuntimeConfigTestResponse } from "@/lib/types/api";

const categoryLabels: Record<RuntimeConfigItem["category"], string> = {
  external_api: "API & Datenquellen",
  notifications: "Benachrichtigungen",
  database: "Datenbank",
  security: "Sicherheit",
  deployment: "Bereitstellung"
};

const categoryOrder: RuntimeConfigItem["category"][] = ["external_api", "notifications", "database", "security", "deployment"];

export function RuntimeConfigPanel({area="all"}: {area?:"all" | "sources" | "operations"}) {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["runtime-config"], queryFn: api.runtimeConfig, staleTime: 30_000 });
  const databaseTargetQuery = useQuery({ queryKey: ["database-target"], queryFn: api.databaseTarget, enabled: area !== "sources", staleTime: 15_000 });
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [clearKeys, setClearKeys] = useState<string[]>([]);
  const [testResults, setTestResults] = useState<Record<string, RuntimeConfigTestResponse>>({});
  const mutation = useMutation({
    mutationFn: () => api.patchRuntimeConfig({ values: cleanDraft(draft), clear_keys: clearKeys }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["runtime-config"], updated);
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      setTestResults({});
      setDraft({});
      setClearKeys([]);
    }
  });
  const testMutation = useMutation({
    mutationFn: ({ key, value }: { key: string; value?: string }) => api.testRuntimeConfig({ key, value }),
    onSuccess: (result) => setTestResults((current) => ({ ...current, [result.key]: result }))
  });
  const switchDatabaseMutation = useMutation({
    mutationFn: (target: DatabaseTarget) => api.switchDatabaseTarget({ target }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["database-target"], updated);
      queryClient.invalidateQueries({ queryKey: ["runtime-config"] });
    }
  });
  const restartServicesMutation = useMutation({
    mutationFn: api.restartRuntimeServices,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["database-target"] })
  });

  const grouped = useMemo(() => {
    const groups = new Map<RuntimeConfigItem["category"], RuntimeConfigItem[]>();
    for (const item of query.data?.items ?? []) {
      if (area === "sources" && item.category !== "external_api") continue;
      if (area === "operations" && item.category === "external_api") continue;
      groups.set(item.category, [...(groups.get(item.category) ?? []), item]);
    }
    return categoryOrder
      .map((category) => ({ category, items: groups.get(category) ?? [] }))
      .filter((group) => group.items.length > 0);
  }, [area, query.data?.items]);
  const pendingCount = Object.keys(cleanDraft(draft)).length + clearKeys.length;

  useUiDraft(pendingCount > 0);

  function setValue(key: string, value: string) {
    mutation.reset();
    setTestResults(current => Object.fromEntries(Object.entries(current).filter(([id]) => id !== key)));
    setDraft((current) => ({ ...current, [key]: value }));
    setClearKeys((current) => current.filter((item) => item !== key));
  }

  function toggleClear(key: string) {
    mutation.reset();
    setDraft((current) => {
      const next = { ...current };
      delete next[key];
      return next;
    });
    setClearKeys((current) => (current.includes(key) ? current.filter((item) => item !== key) : [...current, key]));
  }

  return (
    <section className="rounded border border-[var(--border)] bg-[var(--panel)] p-5">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div>
          {area === "all" && <div className="mb-2 flex items-center gap-2 text-sm text-[var(--green)]">
            <KeyRound size={18} />
            Konfiguration
          </div>}
          <h2 className="text-lg font-semibold">{area === "operations" ? "Datenbank & Betrieb" : area === "sources" ? "Datenquellen & API-Zugänge" : "API-Zugänge im Setup pflegen"}</h2>
          <p className="mt-2 max-w-4xl text-sm leading-6 text-[var(--muted)]">
            {area === "operations"
              ? "Prüfe das Datenbankziel und verwalte die Konfiguration der gemeinsamen Dienste."
              : "Speichere die beiden Alpaca-Felder direkt im Formular. Für alle anderen Zugänge gilt der gemeinsame Speicherknopf."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip tone={pendingCount ? "warning" : "good"}>{pendingCount === 1 ? "1 Änderung" : pendingCount ? `${pendingCount} Änderungen` : "aktuell"}</StatusChip>
          <button
            className="inline-flex items-center gap-2 rounded border border-[var(--border)] bg-[var(--panel)] px-3 py-2 text-sm transition hover:border-emerald-300/60"
            type="button"
            onClick={() => query.refetch()}
          >
            <RotateCw size={15} className={query.isFetching ? "animate-spin text-[var(--green)]" : "text-[var(--muted)]"} />
            Status
          </button>
          {area === "all" && <button
            className="inline-flex items-center gap-2 rounded border border-emerald-300/40 bg-[var(--green-soft)] px-3 py-2 text-sm text-[var(--green)] transition hover:border-emerald-200 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={pendingCount === 0 || mutation.isPending}
            type="button"
            onClick={() => mutation.mutate()}
          >
            <Save size={15} />
            {mutation.isPending ? "Speichert" : "Speichern"}
          </button>}
        </div>
      </div>

      {area !== "sources" && query.data?.note && (
        <div className="mt-4 rounded border border-sky-300/25 bg-[var(--blue-soft)] p-3 text-sm leading-6 text-[var(--blue)]">
          {query.data.note}
        </div>
      )}
      {query.error && (
        <div className="mt-4 rounded border border-rose-300/30 bg-[var(--red-soft)] p-3 text-sm text-[var(--red)]">
          {query.error instanceof Error ? query.error.message : "Runtime-Konfiguration konnte nicht geladen werden."}
        </div>
      )}
      {mutation.error && (
        <div className="mt-4 rounded border border-rose-300/30 bg-[var(--red-soft)] p-3 text-sm text-[var(--red)]">
          {mutation.error instanceof Error ? mutation.error.message : "Runtime-Konfiguration konnte nicht gespeichert werden."}
        </div>
      )}
      {area !== "sources" && <DatabaseTargetControls
        data={databaseTargetQuery.data}
        isFetching={databaseTargetQuery.isFetching}
        restartError={
          restartServicesMutation.error instanceof Error ? restartServicesMutation.error.message : ""
        }
        restartPending={restartServicesMutation.isPending}
        restartResult={restartServicesMutation.data}
        switchError={
          switchDatabaseMutation.error instanceof Error ? switchDatabaseMutation.error.message : ""
        }
        switchPending={switchDatabaseMutation.isPending ? switchDatabaseMutation.variables : null}
        onRefresh={() => databaseTargetQuery.refetch()}
        onRestart={() => restartServicesMutation.mutate()}
        onSwitch={(target) => switchDatabaseMutation.mutate(target)}
      />}

      <fieldset disabled={mutation.isPending} className="mt-5 min-w-0 space-y-4">
        {grouped.map((group) => (
          <RuntimeConfigGroup
            category={group.category}
            clearKeys={clearKeys}
            draft={draft}
            items={group.items}
            key={group.category}
            onClear={toggleClear}
            onChange={setValue}
            onTest={(key) => testMutation.mutate({ key, value: draft[key] })}
            testPendingKey={testMutation.isPending ? testMutation.variables?.key : undefined}
            testResults={testResults}
          />
        ))}
      </fieldset>
      {area !== "all" && pendingCount > 0 && (
        <div className="sticky bottom-4 z-20 mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3 text-sm shadow-lg">
          <span role="status">{pendingCount === 1 ? "1 Änderung" : pendingCount + " Änderungen"}</span>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="app-button" disabled={mutation.isPending}
              onClick={() => {setDraft({}); setClearKeys([]); setTestResults({}); mutation.reset();}}>Verwerfen</button>
            <button type="button" disabled={mutation.isPending} className="rounded-lg bg-teal-800 px-3 py-2 font-semibold text-white!"
              onClick={() => mutation.mutate()}>{mutation.isPending ? "Wird gespeichert …" : "Änderungen speichern"}</button>
          </div>
          {mutation.isError && <p role="alert" className="w-full text-rose-700">Speichern fehlgeschlagen. Prüfe die Eingaben.</p>}
        </div>
      )}
      {area !== "all" && mutation.isSuccess && !pendingCount && <p role="status" className="mt-3 text-sm text-teal-800">Änderungen gespeichert.</p>}
    </section>
  );
}

function RuntimeConfigGroup({
  category,
  clearKeys,
  draft,
  items,
  onChange,
  onClear,
  onTest,
  testPendingKey,
  testResults
}: {
  category: RuntimeConfigItem["category"];
  clearKeys: string[];
  draft: Record<string, string>;
  items: RuntimeConfigItem[];
  onChange: (key: string, value: string) => void;
  onClear: (key: string) => void;
  onTest: (key: string) => void;
  testPendingKey?: string;
  testResults: Record<string, RuntimeConfigTestResponse>;
}) {
  const [open, setOpen] = useState(category !== "security");
  return (
    <details
      className="group rounded border border-[var(--border)] bg-[var(--panel)] p-4"
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3">
        <span className="flex min-w-0 flex-wrap items-center gap-2">
          {iconForCategory(category)}
          <span className="text-base font-semibold">{categoryLabels[category]}</span>
          <StatusChip tone="neutral">{items.length}</StatusChip>
        </span>
        <ChevronDown aria-hidden="true" size={16} className="shrink-0 text-[var(--muted)] group-open:rotate-180" />
      </summary>
      {category === "external_api" && <div className="mt-3"><AlpacaSettingsPanel /></div>}
      <div className="mt-3 grid gap-3 xl:grid-cols-2">
        {items.filter(item => !alpacaKeys.includes(item.key)).map((item) => (
          <RuntimeConfigField
            clearSelected={clearKeys.includes(item.key)}
            draftValue={draft[item.key] ?? ""}
            item={item}
            key={item.key}
            onClear={() => onClear(item.key)}
            onChange={(value) => onChange(item.key, value)}
            onTest={() => onTest(item.key)}
            testPending={testPendingKey === item.key}
            testResult={testResults[item.key]}
          />
        ))}
      </div>
    </details>
  );
}

function DatabaseTargetControls({
  data,
  isFetching,
  onRefresh,
  onRestart,
  onSwitch,
  restartError,
  restartPending,
  restartResult,
  switchError,
  switchPending
}: {
  data?: DatabaseTargetResponse;
  isFetching: boolean;
  onRefresh: () => void;
  onRestart: () => void;
  onSwitch: (target: DatabaseTarget) => void;
  restartError: string;
  restartPending: boolean;
  restartResult?: { ok: boolean; status: string; detail: string; services: string[] };
  switchError: string;
  switchPending: DatabaseTarget | null;
}) {
  return (
    <div className="mt-5 rounded border border-[var(--border)] bg-[var(--panel)] p-4">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Database className="text-[var(--blue)]" size={18} />
            <h3 className="text-base font-semibold">Datenbank-Ziel</h3>
            <StatusChip tone={data?.target === "neon" ? "warning" : "good"}>
              Ziel: {data?.target === "neon" ? "Neon" : "lokal"}
            </StatusChip>
            <StatusChip tone={data?.running_target === "neon" ? "warning" : "good"}>
              Läuft: {data?.running_target === "neon" ? "Neon" : "lokal"}
            </StatusChip>
            {data?.restart_required ? <StatusChip tone="warning">Neustart nötig</StatusChip> : <StatusChip tone="good">aktiv</StatusChip>}
          </div>
          <p className="max-w-4xl text-sm leading-6 text-[var(--muted)]">
            Die Neon-Adresse kann gespeichert und getestet werden, ohne die laufende App umzuschalten.
            Der Wechsel passiert erst über diese Buttons und wird nach dem Neustart der betroffenen Dienste aktiv.
          </p>
          <div className="mt-3 grid gap-2 text-xs text-[var(--muted)] md:grid-cols-3">
            <span>Aktiv: {data?.active_value_preview || "n/a"}</span>
            <span>Lokal: {data?.local_value_preview || "aus ENV/Default"}</span>
            <span>Neon: {data?.neon_configured ? data.neon_value_preview : "nicht gespeichert"}</span>
          </div>
          {data?.message ? <div className="mt-3 text-sm text-[var(--yellow)]">{data.message}</div> : null}
        </div>
        <div className="flex flex-col gap-2 sm:flex-row xl:flex-col">
          <button
            className="inline-flex items-center justify-center gap-2 rounded border border-[var(--border)] bg-[var(--panel)] px-3 py-2 text-sm transition hover:border-emerald-300/60 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={switchPending !== null || data?.target === "local"}
            type="button"
            onClick={() => onSwitch("local")}
          >
            Lokale Postgres verwenden
          </button>
          <button
            className="inline-flex items-center justify-center gap-2 rounded border border-sky-300/35 bg-[var(--blue-soft)] px-3 py-2 text-sm text-[var(--blue)] transition hover:border-sky-200 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={switchPending !== null || data?.target === "neon" || !data?.neon_configured}
            type="button"
            onClick={() => onSwitch("neon")}
          >
            Neon verwenden
          </button>
          <button
            className="inline-flex items-center justify-center gap-2 rounded border border-amber-300/35 bg-[var(--yellow-soft)] px-3 py-2 text-sm text-[var(--yellow)] transition hover:border-amber-200 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={restartPending}
            type="button"
            onClick={onRestart}
          >
            <RotateCw size={15} className={restartPending || isFetching ? "animate-spin" : ""} />
            Dienste neu starten
          </button>
          <button
            className="inline-flex items-center justify-center gap-2 rounded border border-[var(--border)] bg-[var(--panel)] px-3 py-2 text-sm transition hover:border-emerald-300/60"
            type="button"
            onClick={onRefresh}
          >
            Status prüfen
          </button>
        </div>
      </div>
      {switchError ? (
        <div className="mt-3 rounded border border-rose-300/30 bg-[var(--red-soft)] p-3 text-sm text-[var(--red)]">{switchError}</div>
      ) : null}
      {restartError ? (
        <div className="mt-3 rounded border border-rose-300/30 bg-[var(--red-soft)] p-3 text-sm text-[var(--red)]">{restartError}</div>
      ) : null}
      {restartResult ? (
        <div className={["mt-3 rounded border p-3 text-sm leading-6", restartResult.ok ? "border-emerald-300/25 bg-[var(--green-soft)] text-[var(--green)]" : "border-amber-300/30 bg-[var(--yellow-soft)] text-[var(--yellow)]"].join(" ")}>
          {restartResult.detail}
        </div>
      ) : null}
    </div>
  );
}

function RuntimeConfigField({
  clearSelected,
  draftValue,
  item,
  onChange,
  onClear,
  onTest,
  testPending,
  testResult
}: {
  clearSelected: boolean;
  draftValue: string;
  item: RuntimeConfigItem;
  onChange: (value: string) => void;
  onClear: () => void;
  onTest: () => void;
  testPending: boolean;
  testResult?: RuntimeConfigTestResponse;
}) {
  return (
    <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-4">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="font-medium"><GlossaryLabel text={item.label} /></div>
            <StatusChip tone={item.configured ? "good" : item.editable ? "warning" : "neutral"}>
              {item.configured ? sourceLabel(item.source) : "fehlt"}
            </StatusChip>
            {item.runtime_applied ? <StatusChip tone="good">Runtime</StatusChip> : <StatusChip tone="neutral">Bootstrap</StatusChip>}
          </div>
          <p className="mt-1 text-xs leading-5 text-[var(--muted)]">{item.description}</p>
          {item.value_preview ? <div className="mt-2 text-xs tabular-nums text-[var(--muted)]">Aktuell: {item.value_preview}</div> : null}
          {item.restart_required ? (
            <div className="mt-2 flex gap-2 text-xs leading-5 text-[var(--yellow)]">
              <ShieldAlert className="mt-0.5 size-3.5 shrink-0" />
              Änderung wird gespeichert, greift aber erst nach Container-Neustart.
            </div>
          ) : null}
        </div>
        {item.configured && item.editable ? (
          <button
            className={[
              "inline-flex items-center justify-center gap-2 rounded border px-2.5 py-1.5 text-xs transition",
              clearSelected
                ? "border-rose-300/50 bg-[var(--red-soft)] text-[var(--red)]"
                : "border-[var(--border)] bg-[var(--panel)] text-[var(--muted)] hover:border-rose-300/50 hover:text-[var(--red)]"
            ].join(" ")}
            type="button"
            onClick={onClear}
          >
            <Trash2 size={13} />
            {clearSelected ? "Wird gelöscht" : "Löschen"}
          </button>
        ) : null}
      </div>

      {item.editable ? (
        <div className="mt-3">
          <input
            className="input-dark"
            aria-label={item.label}
            autoComplete={item.secret ? "new-password" : "off"}
            placeholder={item.placeholder || item.label}
            type={item.secret ? "password" : "text"}
            value={draftValue}
            onChange={(event) => onChange(event.target.value)}
          />
          <div className="mt-2 flex items-center gap-2 text-xs text-[var(--muted)]">
            <CheckCircle2 size={13} className="text-[var(--green)]" />
            Änderungen werden erst beim Speichern übernommen.
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              className="inline-flex items-center gap-2 rounded border border-sky-300/35 bg-[var(--blue-soft)] px-3 py-2 text-xs text-[var(--blue)] transition hover:border-sky-200 disabled:cursor-not-allowed disabled:opacity-50"
              disabled={testPending}
              type="button"
              onClick={onTest}
            >
              <TestTube2 size={13} />
              {testPending ? "Prüft" : item.key === "NEON_DATABASE_URL" ? "Neon testen" : "Testen"}
            </button>
            {testResult ? (
              <StatusChip tone={testResult.ok ? "good" : "bad"}>{testResult.status}</StatusChip>
            ) : null}
          </div>
          {testResult ? (
            <div className={["mt-2 rounded border p-3 text-xs leading-5", testResult.ok ? "border-emerald-300/25 bg-[var(--green-soft)] text-[var(--green)]" : "border-rose-300/30 bg-[var(--red-soft)] text-[var(--red)]"].join(" ")}>
              {testResult.detail}
            </div>
          ) : null}
        </div>
      ) : (
        <div className="mt-3 rounded border border-dashed border-[var(--border)] bg-[var(--panel)] p-3 text-sm leading-6 text-[var(--muted)]">
          Dieser Wert kann nicht aus der laufenden App heraus gesetzt werden, weil er vor Start von Backend/Frontend/Worker benötigt wird.
        </div>
      )}
    </div>
  );
}

function cleanDraft(draft: Record<string, string>) {
  return Object.fromEntries(Object.entries(draft).filter(([, value]) => value.trim().length > 0));
}

function sourceLabel(source: RuntimeConfigItem["source"]) {
  if (source === "database") return "Gespeichert";
  if (source === "environment") return "Umgebung";
  if (source === "bootstrap_only") return "Bootstrap";
  return "fehlt";
}

function iconForCategory(category: RuntimeConfigItem["category"]) {
  if (category === "database") return <Database className="text-[var(--blue)]" size={18} />;
  if (category === "security") return <LockKeyhole className="text-[var(--yellow)]" size={18} />;
  return <KeyRound className="text-[var(--green)]" size={18} />;
}
