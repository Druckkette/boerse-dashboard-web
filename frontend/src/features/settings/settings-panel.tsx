"use client";
import { GlossaryText, GlossaryLabel, GlossaryField } from "@/components/ui/explanation";


import { useProductUi, useUiDraft } from "@/components/ui/ui-mode-provider";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  BellRing,
  DatabaseZap,
  Rocket,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { StatusChip } from "@/components/ui/status-chip";
import { api } from "@/lib/api/client";
import { normalizedWeights, settingsChanges } from "./settings-draft";
import {
  assessmentCriteria,
  assessmentCriterionLabel,
} from "@/features/stocks/assessment-criteria";
import { AssessmentCriterionNote } from "@/features/stocks/assessment-criterion-note";
import { SellRuleSetupEditor } from "@/features/sell/sell-rule-setup-editor";
import { PositionSellSettings } from "@/features/sell/sell-setup-panel";
import { qualityLabel } from "@/lib/format";
import { AlpacaSettingsPanel } from "./alpaca-settings-panel";
import { AlphaSettingsPanel } from "./alpha-settings-panel";
import { MarketauxSettingsPanel } from "./marketaux-settings-panel";
import { NotificationDeliveryPanel, NotificationSettingsPanel } from "./notification-settings-panel";
import { defaultNotificationPreferences } from "./notification-preferences";
import type { AppSettings, AssessmentScoreWeights } from "@/lib/types/api";

const defaultAssessmentScoreWeights: AssessmentScoreWeights = {
  overall: { technical: 30, fundamental: 30, chart: 30, moving_average: 10 },
  technical: {
    k4_rs_leadership: 30,
    k13_rs_dynamics: 23.3333,
    rs_rating: 20,
    high_position: 10,
    up_down_volume: 8.33335,
    cmf: 8.33335,
  },
  fundamental: { fundamental_core: 83.3333, k9_eps_sales_alignment: 16.6667 },
  chart: {
    price_action_core: 66.6666,
    k35_down_week_quality: 16.6667,
    k38_hh_hl_good_close: 16.6667,
  },
  moving_average: {
    price_above_200_sma: 20,
    price_above_50_sma: 15,
    price_above_21_ema: 10,
    price_above_10_sma: 5,
    ma_order: 15,
    persistence: 15,
    slope: 20,
  },
};

const fallbackSettings: AppSettings = {
  atr_threshold: 1.5,
  risk_per_position_pct: 1,
  target_risk_contribution: 0.2,
  max_depot_loss_lower_pct: 4,
  max_depot_loss_upper_pct: 8,
  position_monitor_enabled: false,
  position_monitor_interval_minutes: 1,
  position_monitor_threshold_atr: 1.5,
  position_monitor_atr_period: 14,
  position_monitor_lookback_days: 420,
  position_monitor_cooldown_hours: 18,
  position_monitor_reference: "previous_close",
  position_monitor_ma_alerts_enabled: true,
  position_monitor_assessment_alerts_enabled: true,
  position_monitor_assessment_interval_minutes: 15,
  pushover_enabled: false,
  pushover_configured: false,
  notification_preferences: defaultNotificationPreferences(),
  rs_rating_source: "computed",
  data_jobs_enabled: true,
  market_ampel_logic: "ibd",
  assessment_score_weights: defaultAssessmentScoreWeights,
  sell_rule_setup: {},
};

const scoreWeightLabels: Record<
  keyof AssessmentScoreWeights,
  { title: string; fields: Record<string, string> }
> = {
  overall: {
    title: "Gewichtung im Gesamtscore",
    fields: {
      technical: "Technical",
      fundamental: "Fundamental",
      chart: "Chart",
      moving_average: "Moving Average",
    },
  },
  technical: {
    title: "Teil-Scores · Technical",
    fields: {
      k4_rs_leadership: assessmentCriterionLabel("k4_rs_leadership"),
      k13_rs_dynamics: assessmentCriterionLabel("k13_rs_dynamics"),
      rs_rating: assessmentCriterionLabel("rs_rating"),
      high_position: assessmentCriterionLabel("high_position"),
      up_down_volume: assessmentCriterionLabel("up_down_volume"),
      cmf: assessmentCriterionLabel("cmf"),
    },
  },
  fundamental: {
    title: "Teil-Scores · Fundamental",
    fields: {
      fundamental_core: assessmentCriterionLabel("fundamental_core"),
      k9_eps_sales_alignment: assessmentCriterionLabel(
        "k9_eps_sales_alignment",
      ),
    },
  },
  chart: {
    title: "Teil-Scores · Chart",
    fields: {
      price_action_core: assessmentCriterionLabel("price_action_core"),
      k35_down_week_quality: assessmentCriterionLabel("k35_down_week_quality"),
      k38_hh_hl_good_close: assessmentCriterionLabel("k38_hh_hl_good_close"),
    },
  },
  moving_average: {
    title: "Teil-Scores · Moving Average",
    fields: {
      price_above_200_sma: assessmentCriterionLabel("price_above_200_sma"),
      price_above_50_sma: assessmentCriterionLabel("price_above_50_sma"),
      price_above_21_ema: assessmentCriterionLabel("price_above_21_ema"),
      price_above_10_sma: assessmentCriterionLabel("price_above_10_sma"),
      ma_order: assessmentCriterionLabel("ma_order"),
      persistence: assessmentCriterionLabel("persistence"),
      slope: assessmentCriterionLabel("slope"),
    },
  },
};

const monitorReferenceDescriptions: Record<
  AppSettings["position_monitor_reference"],
  string
> = {
  high_since_buy:
    "Misst den Rückgang vom höchsten Tageshoch seit dem Kaufdatum.",
  close_since_buy:
    "Misst den Rückgang vom höchsten Tagesschluss seit dem Kaufdatum.",
  entry_price:
    "Misst den Rückgang vom persönlichen Einstandskurs der Position.",
  previous_close:
    "Misst ausschließlich den Rückgang gegenüber dem vorherigen Handelstagesschluss.",
};

import {useMember} from "@/components/member";
import type {SettingId} from "./settings-menu";
export function SettingsPanel({central=false, section, showWeights=false}:{central?:boolean; section?:SettingId; showWeights?:boolean}) {
  const member=useMember();
  const product = useProductUi();
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["settings"],
    queryFn: api.settings,
  });
  const dataDiagnostics = useQuery({
    queryKey: ["settings-data-diagnostics"],
    queryFn: api.dataDiagnostics, enabled: central || !member,
    staleTime: 60_000,
  });
  const readiness = useQuery({
    queryKey: ["system-readiness"],
    queryFn: api.readiness, enabled: central || !member,
    refetchInterval: 30_000,
    staleTime: 15_000,
  });
  const [local, setLocal] = useState<AppSettings | null>(null);
  const [stockRulesDirty, setStockRulesDirty] = useState(false);
  const [legacyTab, setTab] = useState("investment");
  const tab = central ? "system" : section ?? legacyTab;
  useEffect(() => {
    if(central || section) return;
    const routeHash = () => {
      if (["#sell-strategy", "#notifications"].includes(window.location.hash)) setTab("alerts");
      if (window.location.hash === "#marktampel" && !stockRulesDirty) {
        setTab("investment");
        requestAnimationFrame(() => document.getElementById("marktampel")?.scrollIntoView());
      }
    };
    routeHash();
    window.addEventListener("hashchange", routeHash);
    return () => window.removeEventListener("hashchange", routeHash);
  }, [isLoading, stockRulesDirty, central, section]);
  const changes = data && local ? settingsChanges(data, local, central ? "admin" : member ? "personal" : "legacy") : {};
  const changeCount = Object.keys(changes).length;
  const dirty = changeCount > 0;
  const settings = local ?? data ?? fallbackSettings;

  const mutation = useMutation({
    mutationFn: api.patchSettings,
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      queryClient.invalidateQueries({ queryKey: ["market-ampel"] });
      queryClient.invalidateQueries({ queryKey: ["market-overview"] });
      queryClient.invalidateQueries({ queryKey: ["home-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["portfolio-snapshot"] });
      queryClient.invalidateQueries({ queryKey: ["sell-manual"] });
      queryClient.invalidateQueries({ queryKey: ["sell-evaluation"] });
      queryClient.invalidateQueries({ queryKey: ["sell-metrics"] });
      queryClient.invalidateQueries({ queryKey: ["sell-ranking"] });
      for (const key of ["stock-assessment", "stock-screening", "stock-assessment-ranking", "stock-assessment-compare", "top-daily-stocks", "jobs", "portfolio-analysis"]) void queryClient.invalidateQueries({ queryKey: [key] });
      setLocal(null);
    },
  });
  const pushoverMutation = useMutation({
    mutationFn: () =>
      api.startJob({
        type: "pushover_test",
        payload: { mode: "manual", source: "settings" },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function normalizeWeights() {
    update(
      "assessment_score_weights",
      normalizedWeights(settings.assessment_score_weights),
    );
  }

  function update<K extends keyof AppSettings>(key: K, value: AppSettings[K]) {
    setLocal((current) => ({
      ...(current ?? data ?? fallbackSettings),
      [key]: value,
    }));
    mutation.reset();
  }

  function updateNumber(
    key: keyof AppSettings,
    value: number,
    min: number,
    max: number,
    step = 0.1,
  ) {
    if (!Number.isFinite(value)) return;
    const rounded = Math.round(value / step) * step;
    update(
      key,
      Math.max(min, Math.min(max, Number(rounded.toFixed(4)))) as never,
    );
  }

  function updateScoreWeight(
    group: keyof AssessmentScoreWeights,
    key: string,
    value: number,
  ) {
    if (!Number.isFinite(value)) return;
    const base = local ?? data ?? fallbackSettings;
    const currentGroup = base.assessment_score_weights[group] as Record<
      string,
      number
    >;
    const nextGroup = {
      ...currentGroup,
      [key]: Math.max(0, Math.min(100, Number(value.toFixed(4)))),
    };
    if (Object.values(nextGroup).reduce((sum, weight) => sum + weight, 0) <= 0)
      return;
    setLocal({
      ...base,
      assessment_score_weights: {
        ...base.assessment_score_weights,
        [group]: nextGroup,
      },
    });
    mutation.reset();
  }

  function resetScoreWeights() {
    update(
      "assessment_score_weights",
      structuredClone(defaultAssessmentScoreWeights),
    );
  }

  useUiDraft(dirty || stockRulesDirty);
  const invalidRisk =
    settings.max_depot_loss_lower_pct >= settings.max_depot_loss_upper_pct;
  if (isLoading) return <p role="status">Einstellungen werden geladen…</p>;
  if (error || !data)
    return (
      <p
        role="alert"
        className="rounded border border-rose-200 bg-rose-50 p-4 text-rose-700"
      >
        Einstellungen konnten nicht geladen werden. Bitte die Seite neu laden.
      </p>
    );

  return (
    <div className="space-y-4 text-[#172033]">
      {tab === "investment" && data?.calculation_refresh?.status === "required" && <p role="status" className="app-notice">Gewichte gespeichert. Bitte im Aktienranking neu berechnen. Ältere Bewertungen bleiben als solche gekennzeichnet.</p>}
      {tab === "investment" && data?.calculation_refresh?.status === "queued" && <p role="status" className="app-notice">Gewichte gespeichert. Neuberechnung wurde eingereiht.</p>}
      {!central && !section && <>
      {product && <label className="block lg:hidden text-sm font-medium">Einstellungsbereich<select className="input-dark mt-1" value={tab} disabled={stockRulesDirty} onChange={event => setTab(event.target.value)}>{[["investment", "Investmentmodell"], ["risk", "Portfolio & Risiko"], ["alerts", "Überwachung & Alerts"], ...(member?[]:[["system", "Daten & System"]])].map(([id,label]) => <option key={id} value={id}>{label}</option>)}</select></label>}
      <nav
        aria-label="Einstellungsbereiche"
        data-journal-tabs
        className={`${product ? "hidden lg:flex" : "flex"} gap-1 overflow-x-auto rounded-[12px] border border-[#e3e8ef] bg-white p-1`}
      >
        {[
          ["investment", "Investmentmodell"],
          ["risk", "Portfolio & Risiko"],
          ["alerts", "Überwachung & Alerts"],
          ...(member?[]:[["system", "Daten & System"]]),
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={tab === id}
            disabled={stockRulesDirty && id !== "alerts"}
            onClick={() => setTab(id)}
            className={`shrink-0 rounded-[8px] px-4 py-2 text-sm font-medium ${tab === id ? "bg-[#e8f4f2] text-[#0f766e]" : "text-[#687386] hover:bg-[#f6f8fb]"}`}
          >
            {label}
          </button>
        ))}
      </nav></>}
      <fieldset
        disabled={mutation.isPending}
        className="min-w-0 space-y-4 disabled:opacity-70"
      >
        {tab === "investment" && (
          <section id="marktampel" aria-label="Investmentmodell" className="space-y-4">
            {" "}
            <SettingCard
              description="Die IBD-Logik ist der Standard für alle Indizes und zeigt zusätzlich den Powertrend. Die Auswahl gilt für dein Dashboard."
              title="Marktampel-Logik"
              value={
                settings.market_ampel_logic === "ibd"
                  ? "IBD-Logik"
                  : "Buchlogik"
              }
            >
              <div className="space-y-3">
                <Field label="Variante">
                  <select
                    className="w-full rounded-[8px] border border-[#d8e1ea] bg-white px-3 py-2 text-sm text-[#172033] focus:outline-[#0f766e]"
                    value={settings.market_ampel_logic}
                    onChange={(event) =>
                      update(
                        "market_ampel_logic",
                        event.target.value as AppSettings["market_ampel_logic"],
                      )
                    }
                  >
                    <option value="ibd">IBD-Logik (Standard)</option>
                    <option value="current">Buchlogik</option>
                  </select>
                </Field>
                <details>
                  <summary className="cursor-pointer text-sm text-[#0f766e]">
                    Details anzeigen
                  </summary>
                  <p className="mt-2 text-xs leading-5 text-[#687386]">
                    <GlossaryText text={"Bei der IBD-Logik bestätigt ein gültiger Startschuss den Aufwärtstrend direkt. Die strengere Trendprüfung und der Powertrend werden separat ausgewiesen. Die Regeln des Dashboards können von der redaktionellen Einschätzung von IBD abweichen."} /></p>
                </details>
              </div>
            </SettingCard>{" "}
            <SettingCard
              description="Lege fest, wie stark die Hauptscores und ihre Teilkriterien in die Bewertung einfließen. Fehlende Daten werden weiterhin automatisch über die verfügbaren Gewichte renormalisiert."
              title="Gewichtung der Aktienbewertung"
              value="prozentual"
            >
              <div className="space-y-4">
                <p className="text-sm text-[#687386]">
                  {Object.entries(settings.assessment_score_weights.overall)
                    .map(
                      ([key, value]) =>
                        `${scoreWeightLabels.overall.fields[key]} ${Number(value.toFixed(2))} %`,
                    )
                    .join(" · ")}
                </p>
                <details id="assessment-weights" open={showWeights} className="scroll-mt-28">
                  <summary className="cursor-pointer text-sm font-semibold text-[#0f766e]">
                    Gewichtung bearbeiten
                  </summary>
                  <div className="mt-4 space-y-3">
                    {(
                      Object.keys(scoreWeightLabels) as Array<
                        keyof AssessmentScoreWeights
                      >
                    ).map((group) => (
                      <ScoreWeightGroup
                        group={group}
                        key={group}
                        values={
                          settings.assessment_score_weights[group] as Record<
                            string,
                            number
                          >
                        }
                        onChange={(key, value) =>
                          updateScoreWeight(group, key, value)
                        }
                      />
                    ))}
                    <div className="flex flex-col gap-2 border-t border-[#e3e8ef] pt-4 sm:flex-row sm:items-center sm:justify-between">
                      <p className="text-xs leading-5 text-[#687386]">
                        Nach dem Speichern startet die Neuberechnung automatisch.
                        Falls das nicht gelingt, kannst du sie im Aktienranking erneut starten.
                      </p>
                      <button
                        type="button"
                        className="rounded border border-[#d8e1ea] px-3 py-2 text-xs"
                        onClick={normalizeWeights}
                      >
                        Auf 100 % normieren
                      </button>
                      <button
                        className="shrink-0 rounded border border-[#d8e1ea] px-3 py-2 text-xs transition hover:border-emerald-300/60"
                        type="button"
                        onClick={resetScoreWeights}
                      >
                        Standard wiederherstellen
                      </button>
                    </div>
                  </div>
                </details>
              </div>
            </SettingCard>
          </section>
        )}
        {tab === "risk" && (
          <section aria-label="Portfolio & Risiko">
            <SettingCard
              title="Risikomodell"
              description="Standardwerte für Positionsgröße und Depotrisiko. Der Positionsgrößenrechner übernimmt Risiko und Ziel-Risikobeitrag als Vorgaben."
              value="Meine Vorgaben"
            >
              <div className="grid gap-3 md:grid-cols-2">
                <NumberField
                  label="Risiko je Position (%)"
                  value={settings.risk_per_position_pct}
                  min={0.1}
                  max={5}
                  step={0.1}
                  onChange={(value) =>
                    updateNumber("risk_per_position_pct", value, 0.1, 5)
                  }
                />
                <NumberField
                  label="Ziel-Risikobeitrag"
                  value={settings.target_risk_contribution}
                  min={0.05}
                  max={0.5}
                  step={0.01}
                  onChange={(value) =>
                    updateNumber(
                      "target_risk_contribution",
                      value,
                      0.05,
                      0.5,
                      0.01,
                    )
                  }
                />
                <NumberField
                  label="Depotverlust Warnschwelle (%)"
                  value={settings.max_depot_loss_lower_pct}
                  min={0}
                  max={100}
                  step={0.1}
                  onChange={(value) =>
                    updateNumber("max_depot_loss_lower_pct", value, 0, 100)
                  }
                />
                <NumberField
                  label="Depotverlust kritische Schwelle (%)"
                  value={settings.max_depot_loss_upper_pct}
                  min={0}
                  max={100}
                  step={0.1}
                  onChange={(value) =>
                    updateNumber("max_depot_loss_upper_pct", value, 0, 100)
                  }
                />
              </div>
            </SettingCard>
          </section>
        )}
        {(tab === "alerts" || tab === "sell") && (
          <section aria-label="Verkaufsregeln" className="space-y-4">
            <div id="sell-strategy"><SettingCard title="Globale Verkaufsstrategie" description="Dieser Standard gilt für alle Aktien in deinem Depot ohne eigene Regeln. Einzelne Aktienregeln speicherst du separat." value="Standard">
              <SellRuleSetupEditor setup={settings.sell_rule_setup} onChange={(next) => update("sell_rule_setup", next)} />
            </SettingCard></div>
            <PositionSellSettings globalDraftDirty={"sell_rule_setup" in changes} onDirtyChange={setStockRulesDirty} />
          </section>
        )}
        {(tab === "alerts" || tab === "monitor") && (
          <section aria-label="Positionsmonitor" className="space-y-4">
            <SettingCard
              description="Überwacht offene Positionen auf Kurs-, MA- und Bewertungsänderungen."
              title="Positionsmonitor"
              value={settings.position_monitor_enabled ? "aktiv" : "aus"}
            >
              <div className="grid gap-3 md:grid-cols-2">
                <label className="flex items-center justify-between gap-3 rounded border border-[#e3e8ef] bg-[#f9fbfd] px-3 py-2 text-sm">
                  <span>Monitor aktiv</span>
                  <input
                    checked={settings.position_monitor_enabled}
                    className="size-4 accent-[#0f766e]"
                    type="checkbox"
                    onChange={(event) =>
                      update("position_monitor_enabled", event.target.checked)
                    }
                  />
                </label>
                <Field label="Referenz">
                  <select
                    className="w-full rounded-[8px] border border-[#d8e1ea] bg-white px-3 py-2 text-sm text-[#172033] focus:outline-[#0f766e]"
                    value={settings.position_monitor_reference}
                    onChange={(event) =>
                      update(
                        "position_monitor_reference",
                        event.target
                          .value as AppSettings["position_monitor_reference"],
                      )
                    }
                  >
                    <option value="high_since_buy">Tageshoch seit Kauf</option>
                    <option value="close_since_buy">
                      Schlusskurs-Hoch seit Kauf
                    </option>
                    <option value="entry_price">Einstand</option>
                    <option value="previous_close">Vortagesschluss</option>
                  </select>
                </Field>
                <NumberField
                  label="ATR Schwelle"
                  max={10}
                  min={0.5}
                  step={0.1}
                  value={settings.position_monitor_threshold_atr}
                  onChange={(value) =>
                    updateNumber(
                      "position_monitor_threshold_atr",
                      value,
                      0.5,
                      10,
                    )
                  }
                />
                <details className="md:col-span-2">
                  <summary className="cursor-pointer text-sm font-semibold text-[#0f766e]">
                    Erweiterte Monitor-Einstellungen
                  </summary>
                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    {" "}
                    <NumberField
                      label="ATR Periode"
                      max={63}
                      min={5}
                      step={1}
                      value={settings.position_monitor_atr_period}
                      onChange={(value) =>
                        updateNumber(
                          "position_monitor_atr_period",
                          value,
                          5,
                          63,
                          1,
                        )
                      }
                    />
                    <NumberField
                      label="Fallback-Lookback Tage"
                      max={740}
                      min={30}
                      step={5}
                      value={settings.position_monitor_lookback_days}
                      onChange={(value) =>
                        updateNumber(
                          "position_monitor_lookback_days",
                          value,
                          30,
                          740,
                          5,
                        )
                      }
                    />
                    <NumberField
                      label="Bewertung prüfen (Min.)"
                      max={120}
                      min={5}
                      step={5}
                      value={
                        settings.position_monitor_assessment_interval_minutes
                      }
                      onChange={(value) =>
                        updateNumber(
                          "position_monitor_assessment_interval_minutes",
                          value,
                          5,
                          120,
                          5,
                        )
                      }
                    />
                    <p className="rounded-[9px] border border-[#d8e1ea] bg-[#f6f8fb] px-3 py-2 text-xs leading-5 text-[#687386] md:col-span-2">
                      <GlossaryText text={" Brüche und Rückeroberungen von 10-SMA, 21-EMA, 50-SMA und 200-SMA werden mit dem Live-Kurs jede Minute geprüft. Die vollständige Aktienbewertung wird alle"} />{" "}
                      {settings.position_monitor_assessment_interval_minutes}{" "}
                      Minuten verglichen. Welche Anlässe eine Nachricht auslösen,
                      stellst du unter „Benachrichtigungen“ ein.
                    </p>
                    <p className="rounded border border-[#e3e8ef] bg-[#f9fbfd] px-3 py-2 text-xs leading-5 text-[#687386] md:col-span-2">
                      {
                        monitorReferenceDescriptions[
                          settings.position_monitor_reference
                        ]
                      }{" "}
                      <GlossaryText text={" Alle Kurswerte und der ATR werden vor dem Vergleich auf USD normalisiert. Für jede Referenz gilt derselbe Prüfungsrhythmus von einer Minute. Wiederholungen, Eskalationen und Versandzeiten wählst du unter „Benachrichtigungen“. Ein Alarm gilt erst nach bestätigter Zustellung als versendet. Ein neuer Überwachungstag beginnt um 07:30 Uhr deutscher Zeit. "} /></p>
                  </div>
                </details>
              </div>
            </SettingCard>{" "}
            {section && <a className="inline-block text-sm font-semibold text-teal-800" href="#notifications">Benachrichtigungen einstellen →</a>}
          </section>
        )}
        {(tab === "alerts" || tab === "notifications") && (
          <section aria-label="Benachrichtigungen" className="space-y-4">
            {member && <a className="app-button" href="#app">App installieren und Web-Push einrichten →</a>}
            <div id="notifications"><NotificationSettingsPanel
              value={settings.notification_preferences ?? defaultNotificationPreferences()}
              onChange={next => update("notification_preferences", next)}
            /></div>
            <SettingCard
              description="Aktiviere den Versand und prüfe den hinterlegten Pushover-Zugang mit einer Testnachricht."
              title="Pushover"
              value={
                settings.pushover_configured ? "konfiguriert" : "Zugang fehlt"
              }
            >
              <div className="grid gap-3 md:grid-cols-2">
                <label className="flex items-center justify-between gap-3 rounded border border-[#e3e8ef] bg-[#f9fbfd] px-3 py-2 text-sm">
                  <span>Pushover aktiv</span>
                  <input
                    checked={settings.pushover_enabled}
                    className="size-4 accent-[#0f766e]"
                    type="checkbox"
                    onChange={(event) =>
                      update("pushover_enabled", event.target.checked)
                    }
                  />
                </label>
                <button
                  className="inline-flex items-center justify-center gap-2 rounded border border-[#e3e8ef] bg-[#f9fbfd] px-3 py-2 text-sm transition hover:border-emerald-300/60 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={
                    pushoverMutation.isPending ||
                    dirty ||
                    !data?.pushover_enabled ||
                    !data?.pushover_configured
                  }
                  type="button"
                  onClick={() => pushoverMutation.mutate()}
                >
                  <BellRing size={16} />
                  {pushoverMutation.isPending
                    ? "Startet"
                    : "Testnachricht senden"}
                </button>
              </div>
              <p className="mt-3 text-xs text-[#687386]">
                {section && <a className="font-semibold text-teal-800" href="#zugaenge">Pushover-Zugang einrichten → </a>}
                Zum Testen Pushover aktivieren und Änderungen speichern.
              </p>
              {pushoverMutation.isSuccess && (
                <p role="status" className="mt-3 text-sm text-[#0f766e]">
                  Testjob gestartet. Den Versandstatus findest du unter Jobs.
                </p>
              )}
              {pushoverMutation.error && (
                <div className="mt-3 rounded border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
                  {pushoverMutation.error instanceof Error
                    ? pushoverMutation.error.message
                    : "Pushover-Test konnte nicht gestartet werden."}
                </div>
              )}
            </SettingCard>
            <NotificationDeliveryPanel settingsDirty={dirty} />
          </section>
        )}
        {tab === "system" && (central || !member) && (
          <section aria-label="Daten & System" className="space-y-4">
            {!central && <><AlpacaSettingsPanel /><MarketauxSettingsPanel /><AlphaSettingsPanel /></>}
            <SettingCard
              title="Systemstatus"
              description="Aktueller Zustand der geprüften Systemdienste."
              value={
                readiness.data
                  ? {
                      ready: "Betriebsbereit",
                      degraded: "Eingeschränkt",
                      not_ready: "Nicht bereit",
                    }[readiness.data.status]
                  : readiness.isLoading
                    ? "Lädt…"
                    : "Nicht erreichbar"
              }
            >
              <div className="flex flex-wrap gap-2">
                {readiness.data?.checks.map((check) => (
                  <StatusChip
                    key={check.name}
                    tone={
                      check.status === "ok"
                        ? "good"
                        : check.status === "error"
                          ? "bad"
                          : check.status === "warning"
                            ? "warning"
                            : "neutral"
                    }
                  >
                    {check.name}:{" "}
                    {
                      {
                        ok: "OK",
                        error: "Fehler",
                        warning: "Prüfen",
                        unknown: "Unbekannt",
                      }[check.status]
                    }
                  </StatusChip>
                ))}
              </div>
              <Link
                href="/admin/jobs#system-status"
                className="mt-3 inline-block text-sm font-semibold text-[#0f766e]"
              >
                Systemdetails öffnen →
              </Link>
            </SettingCard>
            <SettingCard
              description="Der Schalter steuert neue automatische Marktdaten- und Berichtsläufe. Laufende und manuelle Aufträge, persönliche Alarme und Depotarchive bleiben davon unabhängig."
              title="Datenjobs"
              value={settings.data_jobs_enabled ? "aktiv" : "aus"}
            >
              <div>
                <label className="flex items-center justify-between gap-3 rounded border border-[#e3e8ef] bg-[#f9fbfd] px-3 py-2 text-sm">
                  <span>Datenjobs aktiv</span>
                  <input
                    checked={settings.data_jobs_enabled}
                    className="size-4 accent-[#0f766e]"
                    type="checkbox"
                    onChange={(event) =>
                      update("data_jobs_enabled", event.target.checked)
                    }
                  />
                </label>
              </div>
            </SettingCard>
            {central && member?.is_admin && (
              <SettingCard
                title="RS-Quelle für alle Konten"
                description="Nur die Administration kann die Quelle für Rankings, Aktienbewertungen und automatische Aufträge ändern."
                value={settings.rs_rating_source === "computed" ? "Intern" : "Externe CSV"}
              >
                <Field label="Quelle der RS-Ratings">
                  <select
                    className="w-full rounded-[8px] border border-[#d8e1ea] bg-white px-3 py-2 text-sm text-[#172033] focus:outline-[#0f766e]"
                    value={settings.rs_rating_source}
                    onChange={(event) =>
                      update(
                        "rs_rating_source",
                        event.target.value as AppSettings["rs_rating_source"],
                      )
                    }
                  >
                    <option value="computed">
                      Intern aus Kursdaten berechnen
                    </option>
                    <option value="csv_latest">
                      Externe CSV von Fred verwenden
                    </option>
                  </select>
                </Field>
                <p className="mt-2 text-xs leading-5 text-[#687386]">
                  Fehlt ein Rating in der CSV, verwendet das Dashboard für diese Aktie den geprüften internen Wert
                  des letzten abgeschlossenen US-Handelstags. Bei der CSV gilt das Datum der Datei.
                  Technische RS-Linien werden weiterhin aus Kursdaten berechnet.
                </p>
              </SettingCard>
            )}
            <SettingCard
              title="Datenqualität"
              description={
                dataDiagnostics.data?.summary ??
                (dataDiagnostics.isLoading
                  ? "Datenqualität wird geladen…"
                  : "Datenqualität ist aktuell nicht erreichbar.")
              }
              value={
                dataDiagnostics.data
                  ? qualityLabel(dataDiagnostics.data.decision_status)
                  : "Unbekannt"
              }
            >
              {dataDiagnostics.data && (
                <div className="flex flex-wrap gap-3 text-sm">
                  <span>
                    Kurse: {dataDiagnostics.data.missing_price_count} fehlend ·{" "}
                    {dataDiagnostics.data.stale_price_count} veraltet
                  </span>
                  <span>
                    Fundamentals:{" "}
                    {dataDiagnostics.data.missing_fundamentals_count} fehlend
                  </span>
                  <span>
                    Stop-Abdeckung:{" "}
                    {Math.round(dataDiagnostics.data.stop_coverage_pct)} %
                  </span>
                </div>
              )}
              <Link
                href="/admin/jobs#data-quality"
                className="mt-3 inline-block text-sm font-semibold text-[#0f766e]"
              >
                Datenqualität öffnen →
              </Link>
            </SettingCard>
            <Link
              href="/admin/jobs#data-management"
              className="inline-block text-sm font-semibold text-[#0f766e]"
            >
              Datenverwaltung und 13F-Mapping öffnen →
            </Link>
            {!central && <SettingsWorkflowLinks />}
          </section>
        )}
      </fieldset>
      {(!product || dirty || stockRulesDirty || mutation.isPending || mutation.isError) && <div className={`${product ? "product-save-bar" : "bottom-4"} sticky z-20 rounded-[12px] border border-[#d8e1ea] bg-white p-4 shadow-lg`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span role="status" className="text-sm">
            {mutation.isPending
              ? "Wird gespeichert…"
              : dirty
                ? (changeCount === 1 ? "1 Änderung" : `${changeCount} Änderungen`)
                : stockRulesDirty
                  ? "Aktienregeln ungespeichert · oben speichern oder verwerfen"
                  : mutation.isSuccess
                  ? "✓ Gespeichert"
                  : "Keine ungespeicherten Änderungen"}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              className="rounded border border-[#d8e1ea] px-3 py-2 text-sm disabled:opacity-50"
              disabled={!dirty || mutation.isPending}
              onClick={() => {
                setLocal(null);
                mutation.reset();
              }}
            >
              Verwerfen
            </button>
            <button
              type="button"
              className="rounded bg-[#0f766e] px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
              disabled={!dirty || mutation.isPending || invalidRisk}
              onClick={() => {
                mutation.mutate(changes);
              }}
            >
              Änderungen speichern
            </button>
          </div>
        </div>
        {invalidRisk && (
          <p role="alert" className="mt-2 text-sm text-rose-700">
            Die Depotwarnschwelle muss unter der kritischen Schwelle liegen
            (Portfolio & Risiko).
          </p>
        )}
        {mutation.error && (
          <p role="alert" className="mt-2 text-sm text-rose-700">
            {mutation.error instanceof Error
              ? mutation.error.message
              : "Änderungen konnten nicht gespeichert werden."}
          </p>
        )}
      </div>}
      {product && mutation.isSuccess && !dirty && <p role="status" className="text-sm text-[#0f766e]">Änderungen gespeichert.</p>}
    </div>
  );
}

function ScoreWeightGroup({
  group,
  values,
  onChange,
}: {
  group: keyof AssessmentScoreWeights;
  values: Record<string, number>;
  onChange: (key: string, value: number) => void;
}) {
  const definition = scoreWeightLabels[group];
  const total = Object.values(values).reduce((sum, value) => sum + value, 0);
  const totalIsHundred = Math.abs(total - 100) < 0.01;
  return (
    <details
      open={group === "overall"}
      className="rounded border border-[#e3e8ef] bg-[#f9fbfd] p-4"
    >
      <summary className="mb-3 flex cursor-pointer items-center justify-between gap-3">
        <h3 className="text-sm font-semibold">{definition.title}</h3>
        <span
          className={
            totalIsHundred ? "text-xs text-[#0f766e]" : "text-xs text-amber-700"
          }
        >
          Summe {total.toFixed(1)}%
        </span>
      </summary>
      <div className="grid gap-3 md:grid-cols-2">
        {Object.entries(definition.fields).map(([key, label]) => (
          <div className="text-sm" key={key}>
            <label
              htmlFor={`weight-${group}-${key}`}
              className="mb-1 block text-[#687386]"
            >
              <GlossaryLabel text={label} />
            </label>
            <div className="relative">
              <input
                className="w-full rounded-[8px] border border-[#d8e1ea] bg-white px-3 py-2 text-sm text-[#172033] focus:outline-[#0f766e] pr-8"
                id={`weight-${group}-${key}`}
                aria-describedby={
                  assessmentCriteria[key]?.note
                    ? `weight-note-${group}-${key}`
                    : undefined
                }
                max={100}
                min={0}
                step={0.1}
                type="number"
                value={Number(values[key].toFixed(4))}
                onChange={(event) => onChange(key, Number(event.target.value))}
              />
              <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-[#687386]">
                %
              </span>
            </div>
            <AssessmentCriterionNote
              criterion={key}
              id={`weight-note-${group}-${key}`}
            />
          </div>
        ))}
      </div>
      {!totalIsHundred ? (
        <p className="mt-3 text-xs leading-5 text-amber-700">
          Die Berechnung normiert diese Werte auf 100%. Für eine leichter
          lesbare Konfiguration sollte die Summe 100% betragen.
        </p>
      ) : null}
    </details>
  );
}

function SettingsWorkflowLinks() {
  return (
    <section className="rounded-[14px] border border-[#e3e8ef] bg-white p-5 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
      <div className="mb-4">
        <h2 className="text-base font-semibold">Verwaltung</h2>
        <p className="mt-1 text-sm text-[#687386]">
          Einmalige Einrichtung und Portfolio-Imports sind aus der
          Hauptnavigation hierher verschoben.
        </p>
      </div>
      <div className="flex flex-wrap gap-3">
        <SettingsWorkflowLink
          description="Erststart, Runtime-Secrets, Datenbank-Ziel, Datenjobs und Systemprüfung."
          href="/admin/setup"
          icon={<Rocket size={18} />}
          title="Setup öffnen"
        />
        <SettingsWorkflowLink
          description="Positions-CSV und Trade-Republic-Import als vollständige Importseite."
          href="/portfolio/imports"
          icon={<Upload size={18} />}
          title="Import öffnen"
        />
        <SettingsWorkflowLink
          description="Marktdaten initialisieren, Smart Refresh starten und Worker-Status prüfen."
          href="/admin/jobs"
          icon={<DatabaseZap size={18} />}
          title="Jobs öffnen"
        />
      </div>
    </section>
  );
}

function SettingsWorkflowLink({
  href,
  icon,
  title,
  description,
}: {
  href: string;
  icon: React.ReactNode;
  title: string;
  description: string;
}) {
  return (
    <Link
      className="group flex items-center gap-2 rounded border border-[#d8e1ea] bg-white px-3 py-2 text-sm transition hover:border-[#0f766e]"
      href={href}
      title={description}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="text-[#0f766e]">{icon}</div>
        <ArrowRight
          className="text-[#687386] transition group-hover:translate-x-0.5 group-hover:text-[#0f766e]"
          size={16}
        />
      </div>
      <div className="font-semibold">{title}</div>
    </Link>
  );
}

function SettingCard({
  title,
  description,
  value,
  children,
}: {
  title: string;
  description: string;
  value: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-[14px] border border-[#e3e8ef] bg-white p-5 shadow-[0_5px_18px_rgba(15,23,42,0.05)]">
      <div className="mb-4 flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
        <div>
          <h2 className="text-base font-semibold"><GlossaryLabel text={title} /></h2>
          <p className="mt-1 text-sm text-[#687386]">{description}</p>
        </div>
        <div className="shrink-0"><StatusChip tone="neutral">{value}</StatusChip></div>
      </div>
      {children}
    </div>
  );
}

function NumberField({
  label,
  value,
  min,
  max,
  step,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => void;
}) {
  return (
    <Field label={label}>
      <input
        className="w-full rounded-[8px] border border-[#d8e1ea] bg-white px-3 py-2 text-sm text-[#172033] focus:outline-[#0f766e]"
        max={max}
        min={min}
        step={step}
        type="number"
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </Field>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return <GlossaryField label={label} labelClassName="mb-1 block text-[#687386]">{children}</GlossaryField>;
}
