
import { GlossaryText } from "@/components/ui/explanation";
import { assessmentDisplayText } from "./assessment-display-text";
import { splitMetricDetail } from "./metric-detail-data";

/** Preserve provider text while giving each reporting period its own visual column. */
export function MetricDetail({ text, compact = false }: { text: string; compact?: boolean }) {
  const { periods, notes } = splitMetricDetail(text);
  return <div className="min-w-0 space-y-2 text-xs leading-5 text-[#687386]">
    {periods.length > 0 && <dl className={compact ? "flex flex-wrap gap-x-3 gap-y-1" : "grid gap-2 sm:grid-cols-3"}>
      {periods.map((period, index) => <div key={index} className={compact ? "flex min-w-0 items-baseline gap-1" : "min-w-0 rounded-lg border border-[#e3e8ef] bg-white px-3 py-2"}>
        <dt className="break-words text-[11px] font-medium text-[#687386]">{period.label}</dt>
        <dd className={compact ? "font-semibold tabular-nums text-[#172033]" : "mt-1 text-base font-semibold tabular-nums text-[#172033]"}>{period.value}</dd>
      </div>)}
    </dl>}
    {notes.length > 0 && <ul className="space-y-1">{notes.map((note, index) => <li key={index} className="break-words"><GlossaryText text={assessmentDisplayText(note)} /></li>)}</ul>}
  </div>;
}
