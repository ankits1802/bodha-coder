"use client";

import { useState } from "react";
import type { SameVisitNote } from "@/lib/api/types";
import { flaggedRules, revealRules } from "../noteRules";
import { blockers } from "../reviewTabs";
import type { ReviewTabProps } from "../tabProps";
import { AuditSection } from "./AuditSection";
import { ChangesSection } from "./DecisionSections";
import { DecisionNeeded } from "./DecisionNeeded";
import { LevelScale } from "./LevelScale";
import { EvidenceRow, NoteComment } from "./OverviewSections";
import { OverviewHero } from "./OverviewHero";
import { RulesSection } from "./RulesSection";
import { SeparateVisitsDialog } from "./SameVisitItem";
import { VisitWhy } from "./VisitWhy";

function OverviewDecisions(props: ReviewTabProps) {
  const { detail, permissions } = props;
  const [separating, setSeparating] = useState<SameVisitNote | null>(null);
  const canSeparate = permissions.approve || permissions.compliance;
  return (
    <>
      <DecisionNeeded
        items={blockers(props.groups)}
        onOpen={props.onReveal}
        visits={detail.same_visits}
        onSeparate={canSeparate ? setSeparating : null}
        flags={flaggedRules(detail.rules)}
        onFlag={revealRules}
      />
      {separating ? <SeparateVisitsDialog noteId={detail.note.id} visit={separating} onClose={() => setSeparating(null)} onReplace={props.onReplace} /> : null}
    </>
  );
}

export function OverviewTab(props: ReviewTabProps) {
  const { detail, groups } = props;
  const em = detail.findings.find((finding) => finding.kind === "em");
  const inChanges = em ? groups.changes.some((row) => row.finding.key === em.key) : false;
  return (
    <div className="flex flex-col gap-9">
      <OverviewDecisions {...props} />
      {em ? <OverviewHero em={em} source={detail.note.billed_source ?? null} /> : null}
      {em ? <VisitWhy em={em} /> : null}
      {em && detail.visit_ladder ? <LevelScale em={em} ladder={detail.visit_ladder} /> : null}
      <div className="flex flex-col gap-4 empty:hidden">
        <ChangesSection {...props} />
        {em ? (
          <div className="border-b border-hairline empty:hidden">
            <EvidenceRow em={em} inChanges={inChanges} />
          </div>
        ) : null}
      </div>
      <NoteComment />
      <RulesSection rules={detail.rules} />
      <AuditSection detail={detail} groups={groups} />
    </div>
  );
}
