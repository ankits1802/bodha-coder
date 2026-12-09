"use client";

import { useId, type ReactNode } from "react";
import { auditScore, codingLines, passing, requiredLines, standardLines } from "../auditView";
import { needsDecision } from "../reviewList";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { CheckList } from "./CheckList";
import { DetailRow } from "./DetailRow";
import { AuditRow } from "./GuidanceRows";
import { ReadinessHero } from "./ReadinessHero";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.readiness;
const CODING_SECTION = "checks:coding";
const STANDARDS_SECTION = "checks:standards";

function Labelled({ label, children }: { label: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <SectionLabel id={headingId}>{label}</SectionLabel>
      {children}
    </section>
  );
}

export function AuditTab({ detail, groups }: Pick<ReviewTabProps, "detail" | "groups">) {
  const audit = detail.analysis?.audit;
  const required = requiredLines(audit);
  const coding = codingLines(audit);
  const standards = standardLines(audit);
  const rows = groups.audit;
  return (
    <div className="flex flex-col gap-9">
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
      {coding.length > 0 || standards.length > 0 ? (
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
      ) : null}
    </div>
  );
}
