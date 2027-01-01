"use client";
import { GlossaryLabel, GlossaryField } from "@/components/ui/explanation";


import { Calculator, ChevronDown, RefreshCw } from "lucide-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { StatusChip } from "@/components/ui/status-chip";
import { api } from "@/lib/api/client";
import type { PortfolioPositionSizeRequest, PortfolioPositionSizeResult } from "@/lib/types/api";
import { deskApi } from "@/lib/desk";

type CalculatorMode = "loss_budget" | "risk_contribution";
type StopUnit = "pct" | "usd";
const number = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });



export function PositionSizeCalculator({ defer = false }: { defer?: boolean } = {}) {
  const [open, setOpen] = useState(false);
  const enabled = !defer || open;
  const { data: snapshot } = useQuery({ queryKey: ["portfolio-snapshot"], queryFn: api.portfolioSnapshot, enabled, staleTime: 30_000 });
  const { data: settings } = useQuery({ queryKey: ["settings"], queryFn: api.settings, enabled, staleTime: 60_000 });
  const [mode, setMode] = useState<CalculatorMode>("loss_budget");
  const [stopUnit, setStopUnit] = useState<StopUnit>("pct");
  const [depotValue, setDepotValue] = useState("");
  const [quoteCurrency, setQuoteCurrency] = useState("USD");
  const baseCurrency = snapshot?.currency;
  const fx = useQuery({queryKey:["desk-fx",baseCurrency,quoteCurrency],queryFn:()=>deskApi.fx(baseCurrency!,quoteCurrency),enabled:enabled&&Boolean(baseCurrency&&baseCurrency!==quoteCurrency&&!depotValue),staleTime:60_000});
  const [cash, setCash] = useState("");
  const [riskPct, setRiskPct] = useState("");
  const [targetRiskContribution, setTargetRiskContribution] = useState("");
  const [ticker, setTicker] = useState("");
  const [buyPrice, setBuyPrice] = useState("100");
  const [stopPct, setStopPct] = useState("7");
  const [stopUsd, setStopUsd] = useState("7");

  const [atrPct, setAtrPct] = useState("");
  const [beta, setBeta] = useState("");
  const [marketAtrPct, setMarketAtrPct] = useState("");

  const effectiveDepotValue = depotValue || (baseCurrency===quoteCurrency ? String(snapshot?.total_value ?? "") : fx.data ? String((snapshot?.total_value ?? 0)*fx.data.rate) : "");
  const effectiveRiskPct = riskPct || String(settings?.risk_per_position_pct ?? 1);
  const effectiveTargetRiskContribution =
    targetRiskContribution || String(settings?.target_risk_contribution ?? 0.2);
  const effectiveMarketAtrPct = marketAtrPct || (snapshot?.market_atr_pct ? String(snapshot.market_atr_pct) : "");

  const actualCash = baseCurrency===quoteCurrency ? snapshot?.cash_balance :
    fx.data && snapshot ? snapshot.cash_balance*fx.data.rate : undefined;
  const power = cash || (!depotValue && actualCash!=null ? String(Math.floor(Math.max(0,actualCash)*100)/100) : "");
  const request = useMemo<PortfolioPositionSizeRequest>(
    () => ({
      available_cash: power === "" ? null : Number(power),
      depot_value: positiveNumber(effectiveDepotValue),
      risk_per_position_pct: clamp(positiveNumber(effectiveRiskPct) || 1, 0.1, 5),
      target_risk_contribution: clamp(positiveNumber(effectiveTargetRiskContribution) || 0.2, 0.05, 0.5),
      buy_price: Math.max(positiveNumber(buyPrice), 0.01),
      stop_unit: stopUnit,
      stop_amount: stopUnit === "usd" ? Math.max(positiveNumber(stopUsd), 0.01) : null,
      stop_pct: clamp(positiveNumber(stopPct) || 7, 0.1, 50),
      current_price: optionalNumber(buyPrice),
      atr_pct: optionalNumber(atrPct),
      beta: optionalNumber(beta),
      market_atr_pct: optionalNumber(effectiveMarketAtrPct)
    }),
    [
      power, atrPct,
      beta,
      buyPrice,

      effectiveDepotValue,
      effectiveMarketAtrPct,
      effectiveRiskPct,
      effectiveTargetRiskContribution,
      stopPct,
      stopUnit,
      stopUsd
    ]
  );

  const valid = positiveNumber(buyPrice)>=0.01 && positiveNumber(effectiveDepotValue)>0 &&
    Number(power)>=0 && Number(effectiveRiskPct)===request.risk_per_position_pct &&
    Number(effectiveTargetRiskContribution)===request.target_risk_contribution &&
    (stopUnit==="pct" ? Number(stopPct)===request.stop_pct : Number(stopUsd)>=0.01) &&
    [beta, atrPct, effectiveMarketAtrPct].every(v => v==="" || Number(v)>=0);
  const calculation = useQuery({
    queryKey: ["position-size", request],
    queryFn: () => api.portfolioPositionSize(request),
    enabled: enabled && valid, retry: false, staleTime: 30_000
  });

  const assessment = useMutation({
    mutationFn: async () => {const clean=ticker.trim().toUpperCase();const [data,history]=await Promise.all([api.stockAssessment(clean),api.stockPrices(clean,"1y")]);return {data,history,clean};},
    onSuccess: ({data,history,clean}) => {
      if (clean !== ticker.trim().toUpperCase()) return;
      setBuyPrice("");
      setBeta("");
      setAtrPct("");
      if(history.currency){setQuoteCurrency(history.currency);setDepotValue("");}
      if (data.metrics.last_close) {
        setBuyPrice(String(Number(data.metrics.last_close.toFixed(2))));

      }
      if (data.metrics.atr_pct) {
        setAtrPct(String(Number(data.metrics.atr_pct.toFixed(2))));
      }
      const tickerBeta = data.metrics.beta ?? data.fundamentals?.beta;
      if (tickerBeta != null) {
        setBeta(String(Number(tickerBeta.toFixed(2))));
      }
    }
  });

  return (
    <details className="group rounded border border-[var(--border)] bg-[var(--panel)]" onToggle={event => setOpen(event.currentTarget.open)}>
      <summary className="flex cursor-pointer list-none flex-col gap-3 p-5 marker:hidden md:flex-row md:items-start md:justify-between">
        <div>
          <h2 className="text-base font-semibold">Stückzahl- und Positionsgrößen-Rechner</h2>
          <p className="mt-1 max-w-3xl text-sm leading-6 text-[var(--muted)]">
            Es gilt die kleinste Grenze aus Verlustbudget, verfügbarem Beta-Balancer und Kaufkraft. Die beiden Reiter ändern die Eingaben.
            Ticker-Metriken kommen aus dem gespeicherten Price- und Fundamental-Cache.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusChip tone={assessment.isPending ? "warning" : assessment.data ? "good" : "neutral"}>
            {assessment.isPending ? "lädt" : assessment.data ? "Ticker geladen" : "lokal"}
          </StatusChip>
          <ChevronDown className="size-4 text-[var(--muted)] transition group-open:rotate-180" />
        </div>
      </summary>

      <div className="grid gap-4 border-t border-[var(--border)] p-5 xl:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          <div className="grid gap-2 rounded border border-[var(--border)] bg-[var(--panel)] p-2 sm:grid-cols-2">
            <ModeButton
              active={mode === "loss_budget"}
              description="Verlustbudget und Stopp bearbeiten."
              label="Maximaler Verlust"
              onClick={() => setMode("loss_budget")}
            />
            <ModeButton
              active={mode === "risk_contribution"}
              description="Gewünschter Risikobeitrag geteilt durch Beta-Balancer."
              label="Risikobeitrag"
              onClick={() => setMode("risk_contribution")}
            />
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <Field label={`Depotwert ${quoteCurrency}`}>
              <input className="input-dark" min="0" step="500" type="number" value={effectiveDepotValue} onChange={(event) => setDepotValue(integerInput(event.target.value))} />
            </Field>
            <Field label="Kurswährung"><select aria-label="Kurswährung" className="input-dark" value={quoteCurrency} onChange={event=>{setQuoteCurrency(event.target.value);setDepotValue("");setCash("");}}>{["USD","EUR","GBP","CHF","CAD","JPY","HKD","AUD"].map(currency=><option key={currency}>{currency}</option>)}</select></Field>
            <Field label={`Kaufkraft nach Kosten (${quoteCurrency})`}>
              <input className="input-dark" min="0" step="0.01" type="number" placeholder="Planung bis Depotwert" value={power} onChange={event=>setCash(event.target.value)} />
            </Field>
            <Field label="Ticker optional">
              <input className="input-dark" placeholder="NVDA" value={ticker} disabled={assessment.isPending} onChange={(event) => {
                setTicker(event.target.value.toUpperCase());
                setBeta(""); setAtrPct(""); setBuyPrice(""); assessment.reset();
              }} />
            </Field>
            <Field label="Einstiegspreis">
              <input className="input-dark" min="0.01" step="0.01" type="number" value={buyPrice} onChange={(event) => setBuyPrice(event.target.value)} />
            </Field>
          </div>

          {mode === "loss_budget" ? (
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="Max. Depotverlust %">
                <input className="input-dark" max="5" min="0.1" step="0.1" type="number" value={effectiveRiskPct} onChange={(event) => setRiskPct(event.target.value)} />
              </Field>
              <Field label="Stoppabstand">
                <div className="grid grid-cols-[1fr_92px] gap-2">
                  <input
                    className="input-dark"
                    max={stopUnit === "pct" ? 50 : undefined}
                    min="0.01"
                    step={stopUnit === "pct" ? 0.5 : 0.01}
                    type="number"
                    value={stopUnit === "pct" ? stopPct : stopUsd}
                    onChange={(event) => (stopUnit === "pct" ? setStopPct(event.target.value) : setStopUsd(event.target.value))}
                  />
                  <select aria-label="Einheit des Stoppabstands" className="input-dark" value={stopUnit} onChange={(event) => setStopUnit(event.target.value as StopUnit)}>
                    <option value="pct">%</option>
                    <option value="usd">{quoteCurrency}</option>
                  </select>
                </div>
              </Field>
              <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-3 text-sm leading-5 text-[var(--muted)]">
                Max. Verlust pro Aktie = Einstiegspreis x Stoppabstand. Die Stückzahl wird aus dem Verlustbudget geteilt durch diesen Betrag berechnet.
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="grid gap-3 md:grid-cols-4">
                <Field label="Risikobeitrag">
                  <input
                    className="input-dark"
                    max="0.5"
                    min="0.05"
                    step="0.01"
                    type="number"
                    value={effectiveTargetRiskContribution}
                    onChange={(event) => setTargetRiskContribution(event.target.value)}
                  />
                </Field>
                <Field label="ATR % Aktie">
                  <input className="input-dark" min="0" step="0.1" type="number" value={atrPct} onChange={(event) => setAtrPct(event.target.value)} />
                </Field>
                <Field label="Beta Aktie">
                  <input className="input-dark" min="0" step="0.1" type="number" value={beta} onChange={(event) => setBeta(event.target.value)} />
                </Field>
                <Field label="S&P 500 ATR %">
                  <input
                    className="input-dark"
                    min="0.01"
                    step="0.1"
                    type="number"
                    value={effectiveMarketAtrPct}
                    onChange={(event) => setMarketAtrPct(event.target.value)}
                  />
                </Field>
              </div>
              <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-3 text-sm leading-6 text-[var(--muted)]">
                <span className="font-medium text-[var(--text)]">Risikobeitrag:</span> 0,15 defensiver oder sehr diversifiziert · 0,20 Standard für 8-12 Positionen · 0,30 konzentrierter Stil mit mehr Einzeltitel-Risiko.
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <button
              className="inline-flex items-center gap-2 rounded border border-[var(--border)] bg-[var(--panel)] px-4 py-2 text-sm hover:border-emerald-300/60 disabled:cursor-not-allowed disabled:opacity-50"
              disabled={!ticker.trim() || assessment.isPending}
              type="button"
              onClick={() => assessment.mutate()}
            >
              <RefreshCw size={16} />
              {assessment.isPending ? "lädt" : "Ticker-Metriken laden"}
            </button>
          </div>

          {assessment.error && (
            <div className="rounded border border-rose-300/30 bg-[var(--red-soft)] p-3 text-sm text-[var(--red)]">
              {assessment.error instanceof Error ? assessment.error.message : "Ticker-Metriken konnten nicht geladen werden."}
            </div>
          )}
        </div>

        <div className="space-y-3">{!depotValue&&baseCurrency!==quoteCurrency&&<p className="text-sm text-[#526174]">Depotbasis {baseCurrency||"wird geladen"} · {fx.data?`Umrechnung ${fx.data.rate.toLocaleString("de-DE",{maximumFractionDigits:6})} ${quoteCurrency} je ${baseCurrency} · Stand ${fx.data.as_of}`:"Für eine Stückzahlberechnung fehlt ein bestätigter Wechselkurs."}</p>}{fx.error&&!depotValue&&<p role="alert" className="text-sm text-red-800">{fx.error.message}</p>}{positiveNumber(buyPrice)<=0?<p role="status">Bitte einen positiven Kaufpreis eingeben.</p>:positiveNumber(effectiveDepotValue)>0?(!valid ? <p role="alert">Bitte Kaufkraft, Stopp und Risikogrenzen prüfen.</p> : calculation.error ? <p role="alert">Berechnung fehlgeschlagen. Bitte Eingaben und Verbindung prüfen.</p> : calculation.data ? <ResultCard currency={quoteCurrency} mode={mode} result={calculation.data}/> : <p role="status">Berechne Stückzahl …</p>):<p role="status" className="text-sm text-amber-800">Stückzahl nicht verfügbar. Depotwert in der gewählten Kurswährung ausdrücklich eingeben oder Wechselkurs aktualisieren.</p>}</div>
      </div>
    </details>
  );
}

function ResultCard({ mode, result, currency }: { mode: CalculatorMode; result: PortfolioPositionSizeResult; currency:string }) {
  const money = new Intl.NumberFormat("de-DE", {maximumFractionDigits:0,style:"currency",currency});
  const preciseMoney = new Intl.NumberFormat("de-DE", {minimumFractionDigits:2,maximumFractionDigits:2,style:"currency",currency});
  return (
    <div className="rounded border border-[var(--border)] bg-[var(--panel)] p-4">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <p className="text-sm text-[var(--muted)]">Stückzahl</p>
          <p className="text-3xl font-semibold tabular-nums">{result.recommended_max_shares}</p>
        </div>
        <Calculator className="text-[var(--green)]" size={28} />
      </div>
      <div className="space-y-3 text-sm">
        <Metric label="Positionswert" value={money.format(result.recommended_position_value)} />
        <Metric label="Verlustbudget" value={money.format(result.risk_budget)} />
        <Metric label="Stoppkurs" value={preciseMoney.format(result.stop_price)} />
        <Metric label="Verlustgrenze in Stück" value={String(result.max_shares_by_loss_budget)} />
        <Metric label="Beta-Grenze in Stück" value={result.max_shares_by_balancer?.toString() ?? "nicht verfügbar"} />
        <Metric label="Begrenzung" value={({purchasing_power:"Kaufkraft",loss_budget:"Verlustbudget",beta_balancer:"Beta-Balancer",insufficient_data:"Verlustbudget ohne Beta"})[result.limiting_factor]} />
        {mode==="risk_contribution" && <Metric label="Max. Positionsgewicht laut Beta" value={formatPct(result.max_weight_pct_by_balancer)} />}
      </div>
      {result.warnings.length > 0 && (
        <div className="mt-4 rounded border border-amber-300/30 bg-[var(--yellow-soft)] p-3 text-xs leading-5 text-[var(--yellow)]">
          {result.warnings.join(" ")}
        </div>
      )}
    </div>
  );
}

function ModeButton({
  active,
  description,
  label,
  onClick
}: {
  active: boolean;
  description: string;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      className={[
        "rounded border p-3 text-left transition",
        active
          ? "border-emerald-300/60 bg-[var(--green-soft)] text-[var(--green)]"
          : "border-[var(--border)] bg-[var(--panel)] text-[var(--text)] hover:border-[var(--border)]"
      ].join(" ")}
      type="button"
      onClick={onClick}
    >
      <span className="block text-sm font-semibold">{label}</span>
      <span className="mt-1 block text-xs leading-5 text-[var(--muted)]">{description}</span>
    </button>
  );
}

function positiveNumber(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
}

function optionalNumber(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

function integerInput(value: string) {
  if (!value.trim()) return "";
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < 0) return "";
  return String(Math.trunc(parsed));
}

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

function formatPct(value?: number | null) {
  return value == null ? "-" : `${number.format(value)}%`;
}

const Field = GlossaryField;

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-[var(--border)] pb-2 last:border-b-0">
      <span className="text-[var(--muted)]"><GlossaryLabel text={label} /></span>
      <span className="text-right font-medium tabular-nums">{value}</span>
    </div>
  );
}
