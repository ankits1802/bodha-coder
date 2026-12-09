import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding, NoteDetail } from "@/lib/api/types";
import { measureStatus } from "../findings";
import { refinedPlanOf } from "../refinedPlan";
import { SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { visitLevel } from "../visitLevel";
import { DetailRow } from "./DetailRow";
import { MipsSection } from "./MipsSection";
import { heroStatus } from "./OverviewHero";
import { RefinedPlan } from "./RefinedPlan";
import { VisitLevelNotes } from "./VisitLevelNotes";
import { VisitLevelRows } from "./VisitLevelRows";

const WORDS = REVIEW_TEXT.details;

export function VisitSection({ em }: { em: Finding }) {
  const level = visitLevel(em);
  const status = heroStatus(em, level);
  return (
    <DetailRow id={SECTIONS.visit} title={REVIEW_TEXT.level.title} aside={<StatusDot tone={status.tone}>{status.label}</StatusDot>}>
      {level ? (
        <>
          <VisitLevelRows rows={level.rows} />
          <VisitLevelNotes level={level} em={em} />
        </>
      ) : em.reasoning ? (
        <p className="m-0 text-callout text-secondary">{em.reasoning}</p>
      ) : null}
    </DetailRow>
  );
}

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
