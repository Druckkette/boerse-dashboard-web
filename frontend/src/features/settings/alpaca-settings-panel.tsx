"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Save } from "lucide-react";
import { api } from "@/lib/api/client";
import { useUiDraft } from "@/components/ui/ui-mode-provider";

const ID = "APCA_API_KEY_ID";
const SECRET = "APCA_API_SECRET_KEY";
export const alpacaKeys = [ID, SECRET];

export function AlpacaSettingsPanel() {
  const client = useQueryClient();
  const config = useQuery({ queryKey: ["runtime-config"], queryFn: api.runtimeConfig });
  const items = alpacaKeys.map(key => config.data?.items.find(item => item.key === key));
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [checked, setChecked] = useState(false);
  const dirty = Object.values(draft).some(Boolean);
  const stored = items.every(item => item?.configured);
  const editable = items.every(item => item?.editable);
  const values: Record<string, string> = {};
  for (const key of alpacaKeys) {
    const value = draft[key]?.trim();
    if (value) values[key] = value;
  }
  const missing = alpacaKeys.filter((key, index) => !values[key] && !items[index]?.configured);
  const valid = Object.values(values).every(value => /^[A-Za-z0-9_-]{16,256}$/.test(value));
  const ready = editable && Object.keys(values).length > 0 && !missing.length && valid;
  useUiDraft(dirty);
  useEffect(() => {
    if (!dirty) return;
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const save = useMutation({
    mutationFn: async (remove: boolean) => {
      const result = await api.patchRuntimeConfig(remove
        ? { values: {}, clear_keys: alpacaKeys }
        : { values, clear_keys: [] });
      for (const key of alpacaKeys) {
        const item = result.items.find(row => row.key === key);
        if (!item || (remove ? item.source === "database" : !item.configured || (values[key] && item.source !== "database"))) {
          throw new Error("Alpaca-Status konnte nicht bestätigt werden.");
        }
      }
      return result;
    },
    onSuccess: result => {
      setDraft({});
      setChecked(false);
      client.setQueryData(["runtime-config"], result);
      void client.invalidateQueries({ queryKey: ["private-source-quality"] });
    }
  });

  return <section className="dashboard-section" aria-label="Alpaca Market Data" id="alpaca">
    <h2 className="flex items-center gap-2 text-base font-semibold"><KeyRound size={18} aria-hidden="true" />Alpaca Market Data</h2>
    <p className="mt-1 text-sm">Optionaler Abgleich historischer US-Kurse. Die Zugangsdaten gelten ab dem nächsten Abruf.</p>
    {!editable ? <p className="mt-2 text-sm" role="status">{config.isLoading ? "Zugangsdaten werden geprüft…" : "Alpaca-Konfiguration ist derzeit nicht verfügbar."}</p> :
      <form className="mt-3 space-y-3" onSubmit={event => {
        event.preventDefault();
        if (ready && !save.isPending) save.mutate(false);
      }}>
        <div className="grid gap-3 md:grid-cols-2">
          {items.map(item => item && <label key={item.key} className="block min-w-0 text-sm font-medium">
            {item.label}
            <input type="password" autoComplete="new-password" spellCheck={false} aria-label={item.label}
              className="input-dark mt-1 w-full" disabled={save.isPending} value={draft[item.key] ?? ""}
              placeholder={item.configured ? "Hinterlegt · zum Beibehalten leer lassen" : item.label}
              onChange={event => {
                setDraft({ ...draft, [item.key]: event.target.value });
                setChecked(false);
                save.reset();
              }} />
          </label>)}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" className="app-button inline-flex items-center gap-2 disabled:opacity-60" disabled={!ready || save.isPending}>
            <Save size={16} aria-hidden="true" />{save.isPending && !save.variables ? "Speichert…" : "Alpaca speichern"}
          </button>
          <button type="button" className="app-button" disabled={!dirty || save.isPending} onClick={() => setChecked(true)}>Format prüfen</button>
          {items.some(item => item?.source === "database") && !dirty &&
            <button type="button" className="app-button" disabled={save.isPending}
              onClick={() => { if (window.confirm("Gespeicherte Alpaca-Zugangsdaten löschen?")) save.mutate(true); }}>Alpaca-Zugang löschen</button>}
        </div>
        {save.isError ? <p role="alert" className="text-sm text-red-700">Speichern konnte nicht bestätigt werden. Bitte erneut versuchen.</p> :
          <p role="status" className="text-sm">
            {save.isPending ? "Änderung wird gespeichert…" :
              dirty ? (missing.length || !Object.keys(values).length ? "Noch nicht gespeichert. Bitte Key ID und Secret ergänzen." :
                !valid ? "Ungültiges Format. Pro Feld 16 bis 256 Zeichen ohne Leerzeichen eingeben." :
                checked ? "Format korrekt. Noch nicht gespeichert. Jetzt „Alpaca speichern“ wählen." :
                "Noch nicht gespeichert. „Alpaca speichern“ übernimmt nur die Alpaca-Daten.") :
              stored ? "Key ID und Secret sind hinterlegt. Die Felder bleiben zum Schutz leer." :
              save.isSuccess && save.variables ? "Gespeicherter Alpaca-Zugang gelöscht." :
              items.some(item => item?.configured) ? (items[0]?.configured ? "Key ID hinterlegt. Secret fehlt." : "Secret hinterlegt. Key ID fehlt.") :
              "Key ID und Secret eingeben und „Alpaca speichern“ wählen."}
          </p>}
      </form>}
  </section>;
}
