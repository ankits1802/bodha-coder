"use client";

import { useId, type ReactNode } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import type { AnalysisView } from "@/lib/api/types";
import { auditScore, codingLines, flaggedLines, hasAuditChecks, passing, requiredLines, standardLines } from "../auditView";
import { needsDecision } from "../reviewList";
import { AUDIT_SECTION } from "../reviewView";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { CheckList } from "./CheckList";
import { DetailRow } from "./DetailRow";
import { AuditRow } from "./GuidanceRows";
import { MAJOR_SECTION_SCROLL, MajorHeading, SubHeading } from "./MajorHeading";
import { ReadinessHero } from "./ReadinessHero";

const WORDS = REVIEW_TEXT.readiness;
const CODING_SECTION = "checks:coding";
const STANDARDS_SECTION = "checks:standards";

function Labelled({ label, children }: { label: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <SubHeading id={headingId}>{label}</SubHeading>
      {children}
    </section>
  );
}

function Checks({ audit }: { audit: AnalysisView["audit"] | undefined }) {
  const coding = codingLines(audit);
  const standards = standardLines(audit);
  if (coding.length === 0 && standards.length === 0) return null;
  return (
    <div className="border-b border-hairline">
      {coding.length > 0 ? (
        <DetailRow id={CODING_SECTION} title={REVIEW_TEXT.audit.checks} aside={WORDS.checksAside(passing(coding), coding.length)}>
          <CheckList lines={coding} label={REVIEW_TEXT.audit.checks} />
        </DetailRow>
      ) : null}
      {standards.length > 0 ? (
        <DetailRow id={STANDARDS_SECTION} title={REVIEW_TEXT.audit.cms} aside={WORDS.standardsAside(passing(standards), standards.length)}>
          <CheckList lines={standards} label={REVIEW_TEXT.audit.cms} />
        </DetailRow>
      ) : null}
    </div>
  );
}

interface AuditSectionProps extends Pick<ReviewTabProps, "detail" | "groups"> {
  alone?: boolean;
}

export function AuditSection({ detail, groups, alone = false }: AuditSectionProps) {
  const headingId = useId();
  const audit = detail.analysis?.audit;
  const rows = groups.audit;
  if (rows.length === 0 && !hasAuditChecks(audit)) return alone ? <EmptyState size="sm" title={REVIEW_TEXT.nothingHere} /> : null;
  const required = flaggedLines(requiredLines(audit), detail.documentation ?? null);
  return (
    <section id={AUDIT_SECTION} aria-labelledby={headingId} className={alone ? "flex flex-col gap-7" : `flex flex-col gap-7 border-t border-separator pt-8 ${MAJOR_SECTION_SCROLL}`}>
      <MajorHeading id={headingId}>{REVIEW_TEXT.overview.readiness}</MajorHeading>
      <ReadinessHero detail={detail} score={auditScore(detail)} findings={rows.length} required={required} />
      {required.length > 0 ? (
        <Labelled label={WORDS.requiredTitle}>
          <div className="border-b border-hairline">
            <CheckList lines={required} label={WORDS.requiredTitle} />
          </div>
        </Labelled>
      ) : null}
      {rows.length > 0 ? (
        <Labelled label={WORDS.findingsTitle}>
          <div className="border-b border-hairline">
            {rows.map((row) => (
              <AuditRow key={row.finding.key} finding={row.finding} needsDecision={needsDecision(row)} />
            ))}
          </div>
        </Labelled>
      ) : null}
      <Checks audit={audit} />
    </section>
  );
}
