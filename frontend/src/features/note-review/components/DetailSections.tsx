import type { Finding, NoteDetail } from "@/lib/api/types";
import { measureStatus } from "../findings";
import { refinedPlanOf } from "../refinedPlan";
import { SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { DetailRow } from "./DetailRow";
import { MipsSection } from "./MipsSection";
import { RefinedPlan } from "./RefinedPlan";

const WORDS = REVIEW_TEXT.details;

export function PlanSection({ detail }: { detail: Pick<NoteDetail, "analysis"> }) {
  const plan = refinedPlanOf(detail);
  if (plan === null) return null;
  return (
    <DetailRow id={SECTIONS.plan} title={REVIEW_TEXT.refined.title} aside={WORDS.planAside}>
      <RefinedPlan text={plan} />
    </DetailRow>
  );
}

export function GuidanceSection({ detail }: { detail: Pick<NoteDetail, "analysis"> }) {
  const guidance = detail.analysis?.cdi.summaryGuidance?.trim();
  if (!guidance) return null;
  return (
    <DetailRow id={SECTIONS.guidance} title={WORDS.guidance} aside={guidance}>
      <p className="m-0 text-body leading-relaxed">{guidance}</p>
    </DetailRow>
  );
}

export function MipsDetail({ findings }: { findings: Finding[] }) {
  const measures = findings.filter((item) => item.kind === "mips");
  if (measures.length === 0) return null;
  const met = measures.filter((item) => measureStatus(item) === "met").length;
  return (
    <DetailRow id={SECTIONS.mips} title={WORDS.mips} aside={WORDS.mipsMet(met, measures.length)}>
      <MipsSection measures={measures} />
    </DetailRow>
  );
}
