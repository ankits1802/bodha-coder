"use client";

import { useId, useState } from "react";
import type { SameVisitNote } from "@/lib/api/types";
import { markTone } from "../findings";
import { blockers } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { BilledSection, ChangesSection, RiskSection, SupportedSection } from "./DecisionSections";
import { DecisionNeeded } from "./DecisionNeeded";
import { GuidanceSection, MipsDetail, PlanSection, VisitSection } from "./DetailSections";
import { OverviewHero } from "./OverviewHero";
import { QuoteList } from "./QuoteButton";
import { ClaimChecksSection, DaySection } from "./RemoteSections";
import { SeparateVisitsDialog } from "./SameVisitItem";
import { SectionLabel } from "./SectionLabel";

function OverviewDetails(props: ReviewTabProps) {
  const { detail } = props;
  const headingId = useId();
  const em = detail.findings.find((finding) => finding.kind === "em");
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <SectionLabel id={headingId}>{REVIEW_TEXT.details.title}</SectionLabel>
      <div className="border-b border-hairline">
        {em ? <VisitSection em={em} /> : null}
        <ChangesSection {...props} />
        <PlanSection detail={detail} />
        {detail.analysis ? <ClaimChecksSection noteId={detail.note.id} claim={detail.claim} /> : null}
        <GuidanceSection detail={detail} />
        <RiskSection {...props} />
        <MipsDetail findings={detail.findings} />
        <DaySection noteId={detail.note.id} />
        <SupportedSection {...props} />
        <BilledSection {...props} />
      </div>
    </section>
  );
}

function OverviewDecisions(props: ReviewTabProps) {
  const { detail, permissions } = props;
  const [separating, setSeparating] = useState<SameVisitNote | null>(null);
  const canSeparate = permissions.approve || permissions.compliance;
  return (
    <>
      <DecisionNeeded items={blockers(props.groups)} onOpen={props.onReveal} visits={detail.same_visits} onSeparate={canSeparate ? setSeparating : null} />
      {separating ? <SeparateVisitsDialog noteId={detail.note.id} visit={separating} onClose={() => setSeparating(null)} onReplace={props.onReplace} /> : null}
    </>
  );
}

export function OverviewTab(props: ReviewTabProps) {
  const evidenceId = useId();
  const em = props.detail.findings.find((finding) => finding.kind === "em");
  return (
    <div className="flex flex-col gap-9">
      <OverviewDecisions {...props} />
      {em ? <OverviewHero em={em} ladder={props.detail.visit_ladder} /> : null}
      {em && em.evidence.length > 0 ? (
        <section aria-labelledby={evidenceId} className="flex flex-col gap-3">
          <SectionLabel id={evidenceId}>{REVIEW_TEXT.evidence}</SectionLabel>
          <QuoteList quotes={em.evidence} tone={markTone(em)} variant="block" />
        </section>
      ) : null}
      <OverviewDetails {...props} />
    </div>
  );
}
