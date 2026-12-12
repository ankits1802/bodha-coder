import type { ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Chevron } from "@/components/ui/Chevron";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import type { NoteDetail } from "@/lib/api/types";
import { auditScore, codingLines, passing, requiredLines } from "../auditView";
import { meatMissed, meatRows } from "../cdiView";
import { auditRiskCount, highestAuditRisk, severityTone } from "../findings";
import { REVIEW_TEXT } from "../strings";

const WORDS = REVIEW_TEXT.overview;

interface Figure {
  label: string;
  value: string;
  tone: StatusTone;
  note: string;
}

function figures(detail: Pick<NoteDetail, "analysis" | "findings">): Figure[] {
  const audit = detail.analysis?.audit;
  const score = auditScore(detail);
  const highest = highestAuditRisk(detail.findings);
  const meat = meatRows(detail.findings);
  const missed = meatMissed(meat);
  const required = requiredLines(audit);
  const coding = codingLines(audit);
  const risk = highest ? REVIEW_TEXT.readiness.risk(highest, auditRiskCount(detail.findings)) : REVIEW_TEXT.readiness.noRisk;
  const rows: (Figure | null)[] = [
    score !== null ? { label: WORDS.score, value: String(score), tone: highest ? severityTone(highest) : "ok", note: risk } : null,
    meat.length > 0 ? { label: WORDS.meat, value: WORDS.of(meat.length - missed, meat.length), tone: missed ? "warn" : "ok", note: WORDS.meatNote(missed) } : null,
    required.length > 0
      ? { label: WORDS.required, value: WORDS.of(passing(required), required.length), tone: passing(required) < required.length ? "bad" : "ok", note: WORDS.requiredNote(required.length - passing(required)) }
      : null,
    coding.length > 0
      ? { label: WORDS.checks, value: WORDS.of(passing(coding), coding.length), tone: passing(coding) < coding.length ? "warn" : "ok", note: WORDS.checksNote(coding.length - passing(coding)) }
      : null,
  ];
  return rows.filter((row): row is Figure => row !== null);
}

function Note({ figure }: { figure: Figure }): ReactNode {
  return <StatusDot tone={figure.tone}>{figure.note}</StatusDot>;
}

export function ReadinessSummary({ detail, onOpen }: { detail: Pick<NoteDetail, "analysis" | "findings">; onOpen: () => void }) {
  const shown = figures(detail);
  if (shown.length === 0) return null;
  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="m-0 font-sans text-title3 font-bold tracking-snug">
          {WORDS.readiness}
        </h2>
        <Button variant="plain" size="sm" aria-label={WORDS.openLabel} onClick={onOpen}>
          {WORDS.open} <Chevron className="flex-none text-tertiary" />
        </Button>
      </div>
      <StatGrid label={WORDS.readiness}>
        {shown.map((figure) => (
          <StatCell key={figure.label} label={figure.label} value={figure.value} note={<Note figure={figure} />} />
        ))}
      </StatGrid>
    </div>
  );
}
