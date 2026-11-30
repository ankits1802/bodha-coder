"use client";

import { useId, useState } from "react";
import { TextButton } from "@/components/ui/TextButton";
import type { AnalysisView, NoteDetail } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { AuditChecklist } from "./AuditChecklist";
import { MipsSection } from "./MipsSection";
import { ReviewSection } from "./ReviewSection";

function AuditSummary({ audit }: { audit: AnalysisView["audit"] }) {
  const words = REVIEW_TEXT.audit;
  const score = audit.overallComplianceScore;
  if (!audit.auditSummary && typeof score !== "number") return null;
  return (
    <ReviewSection title={words.summary}>
      {typeof score === "number" ? (
        <p className="m-0 text-callout text-secondary">
          {words.score} <span className="font-semibold text-label tabular-nums">{score}</span>
        </p>
      ) : null}
      {audit.auditSummary ? <p className="m-0">{audit.auditSummary}</p> : null}
    </ReviewSection>
  );
}

function hasAudit(audit: AnalysisView["audit"] | undefined): boolean {
  if (!audit) return false;
  const lists = [audit.requiredElements, audit.codingCompliance, audit.cmsCDICompliance];
  return Boolean(audit.auditSummary) || typeof audit.overallComplianceScore === "number" || lists.some((list) => Boolean(list?.length));
}

export function hasGuidance(detail: Pick<NoteDetail, "analysis" | "findings">): boolean {
  const cdi = detail.analysis?.cdi;
  if (cdi?.summaryGuidance || cdi?.codeLinkingOpportunities?.length) return true;
  return hasAudit(detail.analysis?.audit) || detail.findings.some((item) => item.kind === "mips");
}

function Checklist({ detail, audit }: { detail: NoteDetail; audit: AnalysisView["audit"] | null }) {
  return (
    <>
      {audit ? <AuditChecklist audit={audit} /> : null}
      <MipsSection measures={detail.findings.filter((item) => item.kind === "mips")} />
    </>
  );
}

function hasChecklist(detail: NoteDetail, audit: AnalysisView["audit"] | null): boolean {
  const lists = audit ? [audit.requiredElements, audit.codingCompliance, audit.cmsCDICompliance] : [];
  return lists.some((list) => Boolean(list?.length)) || detail.findings.some((item) => item.kind === "mips");
}

function FoldedChecklist({ detail, audit }: { detail: NoteDetail; audit: AnalysisView["audit"] | null }) {
  const [open, setOpen] = useState(false);
  const bodyId = useId();
  if (!hasChecklist(detail, audit)) return null;
  return (
    <>
      <div className="border-t border-hairline px-5 py-3.5">
        <TextButton aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen(!open)}>
          {REVIEW_TEXT.audit.checklist}
        </TextButton>
      </div>
      <div id={bodyId} hidden={!open}>
        {open ? <Checklist detail={detail} audit={audit} /> : null}
      </div>
    </>
  );
}

export function GuidanceSections({ detail, checklistOpen }: { detail: NoteDetail; checklistOpen: boolean }) {
  const words = REVIEW_TEXT.wording;
  const guidance = detail.analysis?.cdi.summaryGuidance ?? null;
  const links = detail.analysis?.cdi.codeLinkingOpportunities ?? [];
  const audit = detail.analysis?.audit ?? null;
  return (
    <>
      {guidance ? (
        <ReviewSection title={words.guidance}>
          <p className="m-0">{guidance}</p>
        </ReviewSection>
      ) : null}
      {links.length > 0 ? (
        <ReviewSection title={words.linking}>
          <ul className="m-0 flex flex-col gap-1.5 pl-4.5">
            {links.map((link) => (
              <li key={`${link.diagnosis}-${link.suggestion}`}>
                <span className="font-medium">{link.diagnosis}</span>
                <span className="block text-callout text-secondary">{link.suggestion}</span>
              </li>
            ))}
          </ul>
        </ReviewSection>
      ) : null}
      {audit ? <AuditSummary audit={audit} /> : null}
      {checklistOpen ? <Checklist detail={detail} audit={audit} /> : <FoldedChecklist detail={detail} audit={audit} />}
    </>
  );
}
