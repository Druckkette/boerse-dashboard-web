"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { StudioPreferences } from "@/components/studio/shell";
import {accountCall,useMember} from "@/components/member";
export type UiMode = "studio" | "classic" | "journal" | "product";
const UiContext = createContext<{
  mode: UiMode;
  changeMode: (mode: UiMode) => void;
}>({ mode: "product", changeMode: () => undefined });
const DraftRegistry = createContext<(id: string, dirty: boolean) => void>(
  () => undefined,
);
const DraftCount = createContext(0);

// Keep draft updates outside the mode context: typing must not remount table editors.
export function UiModeProvider({
  initialMode,
  children,
}: {
  initialMode: UiMode;
  children: ReactNode;
}) {
  const [mode, setMode] = useState(initialMode);
  const draftIds = useRef(new Set<string>());
  const [drafts, setDrafts] = useState(0);
  const registerDraft = useCallback((id: string, dirty: boolean) => {
    if (draftIds.current.has(id) === dirty) return;
    if (dirty) draftIds.current.add(id);
    else draftIds.current.delete(id);
    setDrafts(draftIds.current.size);
  }, []);
  const member = useMember();
  const pending = useRef(false);
  const changeMode = useCallback(async (next: UiMode) => {
    if (draftIds.current.size || pending.current || next===mode) return;
    if (member) {
      pending.current = true;
      try { await accountCall("me",{design:next},"PATCH"); }
      catch { window.alert("Darstellung konnte nicht gespeichert werden."); return; }
      finally { pending.current=false; }
    } else document.cookie = `dashboard-ui=${next}; Path=/; Max-Age=31536000; SameSite=Lax${location.protocol === "https:" ? "; Secure" : ""}`;
    document.documentElement.dataset.ui = next==="journal"?"product":next;
    document.documentElement.dataset.design = next;
    setMode(next);
  }, [member,mode]);
  const preference = useMemo(() => ({ mode, changeMode }), [mode, changeMode]);
  return (
    <UiContext.Provider value={preference}>
      <DraftRegistry.Provider value={registerDraft}>
        <DraftCount.Provider value={drafts}>{children}</DraftCount.Provider>
      </DraftRegistry.Provider>
    </UiContext.Provider>
  );
}
export const useUiMode = () => useContext(UiContext);
export const useStudio = () => useUiMode().mode === "studio";
export const useProductUi = () => useUiMode().mode !== "classic";
export function useHasUiDraft() { return useContext(DraftCount) > 0; }
export function useUiDraft(dirty: boolean) {
  const id = useId();
  const registerDraft = useContext(DraftRegistry);
  useEffect(() => {
    registerDraft(id, dirty);
    return () => registerDraft(id, false);
  }, [dirty, id, registerDraft]);
}
export function UiModeSwitch() {
  const { mode, changeMode } = useUiMode();
  const drafts = useContext(DraftCount);
  return (
    <button
      disabled={drafts > 0}
      type="button"
      className="ui-mode-switch rounded-lg border border-[#d8e1ea] bg-white px-3 py-2 text-xs font-semibold text-[#475569] disabled:opacity-50"
      aria-label={
        mode === "product"
          ? "Zur klassischen Ansicht wechseln"
          : "Zur neuen Ansicht wechseln"
      }
      title={
        drafts
          ? "Offene Änderungen zuerst speichern oder verwerfen, dann die Ansicht wechseln."
          : "Nur die Darstellung ändern. Daten und Einstellungen bleiben erhalten."
      }
      onClick={() => changeMode(mode === "product" ? "journal" : "product")}
    >
      {mode === "product" ? "Klassische Ansicht" : "Neue Ansicht"}
    </button>
  );
}

export function DesignChoice() {
  const {mode,changeMode}=useUiMode();
  const drafts=useContext(DraftCount);
  const member=useMember();
  const designs = [
    ["studio","Studio","Große Charts, klare Tabellen und eine persönliche Übersicht"],
    ["product","Kompaktes Design","Prüfpunkte, Schnellzugriff und gruppierte Navigation"],
    ["journal","Klassisches Design","Bisherige Startseite und die vertraute Navigation"],
    ["classic","Ursprüngliche Ansicht","Ältere Tabellenansicht mit breiter Seitenleiste"]
  ] as const;
  return <section id="darstellung" className="dashboard-section scroll-mt-32">
    <h2 className="text-lg font-semibold">Darstellung</h2>
    <p className="my-3 text-sm text-[#526174]">{drafts?"Bitte zuerst offene Änderungen speichern oder verwerfen.":member?"Die Auswahl gilt für dein Konto.":"Die Auswahl wird in diesem Browser gespeichert."}</p>
    <div className="grid gap-3 sm:grid-cols-2">{designs.map(([id,label,hint])=>
      <button key={id} type="button" disabled={drafts>0} aria-pressed={mode===id} onClick={()=>changeMode(id)}
        className={`rounded-xl border p-4 text-left disabled:opacity-60 ${mode===id?"border-teal-700 bg-teal-50 text-teal-900":"border-slate-200 bg-white text-slate-800"}`}>
        <strong>{mode===id?"✓ ":""}{label}</strong><span className="mt-1 block text-sm">{hint}</span>
      </button>)}</div>
  {mode==="studio"&&<details className="studioDisclosure" open><summary>Übersicht, Farbschema und Tabellen</summary><StudioPreferences/></details>}
  </section>;
}
