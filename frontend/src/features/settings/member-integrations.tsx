"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useUiDraft } from "@/components/ui/ui-mode-provider";
import { api } from "@/lib/api/client";
import type { RuntimeConfigItem } from "@/lib/types/api";

export function MemberIntegrations() {
  const query = useQuery({ queryKey: ["personal-integrations"], queryFn: api.runtimeConfig });
  return <section className="dashboard-section">
    <h2 className="text-lg font-semibold">Persönliche Zugänge</h2>
    <p className="mt-1 mb-4 text-sm text-slate-600">Die Zugangsdaten gelten nur für dein Konto. Speichere jeden Wert einzeln.</p>
    {query.isLoading && <p role="status">Zugänge werden geladen …</p>}
    {query.isError && <p role="alert">Konfiguration derzeit nicht verfügbar.</p>}
    <div className="grid gap-3 xl:grid-cols-2">
      {query.data?.items.filter(item => item.editable).map(item =>
        <AccessField key={item.key} item={item}/>)}
    </div>
    <a className="mt-5 inline-block text-sm font-semibold text-teal-800" href="#notifications">
      Benachrichtigungen und Versand einstellen →
    </a>
  </section>;
}

function AccessField({ item }: {item: RuntimeConfigItem}) {
  const client = useQueryClient();
  const mode = item.key === "PUSHOVER_DRY_RUN";
  const storedMode = /^(0|false|off|no)$/i.test(item.value_preview) ? "false" :
    /^(1|true|on|yes)$/i.test(item.value_preview) ? "true" : "";
  const [value, setValue] = useState<string | null>(null);
  const draft = value ?? (mode ? storedMode : "");
  const dirty = mode ? draft !== storedMode : Boolean(draft.trim());
  useUiDraft(dirty);
  const save = useMutation({
    mutationFn: (remove: boolean) => api.patchRuntimeConfig(remove
      ? { clear_keys: [item.key] } : { values: { [item.key]: draft.trim() } }),
    onSuccess: result => {
      client.setQueryData(["personal-integrations"], result);
      setValue(null);
      void client.invalidateQueries({queryKey: ["settings"]});
    },
  });
  const update = (next: string) => { setValue(next); save.reset(); };
  return <form className="flex min-w-0 flex-col gap-3 rounded-xl border border-slate-200 p-4 text-sm"
    onSubmit={event => {
      event.preventDefault();
      if (dirty && !save.isPending) save.mutate(false);
    }}>
    <label className="flex flex-1 flex-col gap-2 font-semibold">
      <span>{mode ? "Pushover-Versand" : item.label}</span>
      <span className="mb-auto text-xs font-normal text-slate-600">
        {mode ? "Im Testbetrieb werden keine Nachrichten verschickt." :
          item.configured ? "Hinterlegt. Ein neuer Wert ersetzt den bisherigen." : "Noch nicht hinterlegt."}
      </span>
      {mode ?
        <select className="input-dark w-full" disabled={save.isPending} value={draft} onChange={e => update(e.target.value)}>
          {!storedMode && <option value="" disabled>Systemvorgabe</option>}
          <option value="true">Testbetrieb</option><option value="false">Versand aktiv</option>
        </select> :
        <input required type="password" className="input-dark w-full" disabled={save.isPending} value={draft}
          onChange={e => update(e.target.value)} autoComplete="new-password" placeholder="Neuen Wert eingeben"/>}
    </label>
    <div className="flex flex-wrap items-center gap-3">
      <button className="rounded-lg bg-teal-800 px-3 py-2 font-semibold text-white! disabled:opacity-50"
        disabled={!dirty || save.isPending}>Speichern</button>
      {dirty && <button type="button" disabled={save.isPending} onClick={() => { setValue(null); save.reset(); }}>Verwerfen</button>}
      {!dirty && item.source === "database" && <button type="button" disabled={save.isPending}
        onClick={() => {if (confirm(item.label + " entfernen?")) save.mutate(true);}}>Entfernen</button>}
    </div>
    {save.isSuccess && <p role="status">{save.variables ? "Wert entfernt." : "Gespeichert."}</p>}
    {save.isError && <p role="alert" className="text-rose-700">Speichern fehlgeschlagen. Prüfe deine Eingabe.</p>}
  </form>;
}
