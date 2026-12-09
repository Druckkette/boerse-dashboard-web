import { Explanation, GlossaryText } from "@/components/ui/explanation";
import { findReasonExplanation, splitAssessmentReason } from "@/lib/glossary/index";
import { assessmentDisplayText } from "./assessment-display-text";
import { MetricDetail } from "./metric-detail";

/** Resolve the source label before formatting operators or separating measured values. */
export function ReasonText({ text }: { text: string }) {
  const explanation = findReasonExplanation(text);
  const label = assessmentDisplayText(text);
  return explanation ? <Explanation label={label} text={explanation.description} term={!/\s/.test(label.trim())} /> : <GlossaryText text={label} />;
}

export function AssessmentReason({ text }: { text: string }) {
  const { label, detail } = splitAssessmentReason(text);
  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
      <div className="min-w-0 max-w-full break-words font-semibold leading-5 text-[#172033]">
        <ReasonText text={label} />
      </div>
      {detail && (
        <div className="min-w-0 max-w-full tabular-nums">
          <MetricDetail text={detail} compact />
        </div>
      )}
    </div>
  );
}
