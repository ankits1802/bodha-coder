import { KeyHint } from "@/components/shared/shortcuts/KeyHint";
import { Button } from "@/components/ui/Button";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteText } from "@/lib/api/types";
import { codeAfterLabel, codeLabel, formatRiskScore, latestBilled, quoteCheck, riskSummary } from "../findings";
import { needsDecision, type ReviewRow } from "../reviewList";
import { SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { BilledCodesEditor } from "./BilledCodesEditor";
import { DecidableRow, type DecisionProps } from "./DecidableRow";
import { DetailRow } from "./DetailRow";
import { FindingRow } from "./FindingRow";
import { WordingBlock } from "./GuidanceRows";
import { RiskSummarySection } from "./RiskSummarySection";

const WORDS = REVIEW_TEXT.details;

interface ReviewRowsProps {
  rows: ReviewRow[];
  decision: DecisionProps;
  texts: NoteText[];
  whyAbove?: boolean;
}

export function ReviewRows({ rows, decision, texts, whyAbove = false }: ReviewRowsProps) {
  if (rows.length === 0) return null;
  return (
    <ul className="m-0 list-none p-0">
      {rows.map((row) => (
        <DecidableRow key={row.finding.key} finding={row.finding} decision={decision} quote={quoteCheck(row.finding, texts)} whyAbove={whyAbove}>
          {row.wording.map((gap) => (
            <WordingBlock key={gap.key} gap={gap} />
          ))}
        </DecidableRow>
      ))}
    </ul>
  );
}

function changeSummary(rows: ReviewRow[]): string {
  const only = rows.length === 1 ? rows[0]?.finding : undefined;
  if (!only) return WORDS.changeCount(rows.length);
  return [only.code_before, codeAfterLabel(only)].filter(Boolean).join(" → ") || only.title;
}

export function ChangesSection(props: ReviewTabProps) {
  const rows = props.groups.changes;
  if (rows.length === 0) return null;
  return (
    <DetailRow id={SECTIONS.changes} title={WORDS.changes} aside={changeSummary(rows)} needsDecision={rows.some(needsDecision)}>
      <ReviewRows rows={rows} decision={props.decision} texts={props.detail.texts} whyAbove />
    </DetailRow>
  );
}

export function RiskSection(props: ReviewTabProps) {
  const rows = props.groups.hcc;
  const summary = riskSummary(props.detail.findings);
  if (rows.length === 0 && summary === null) return null;
  const aside = summary?.available ? WORDS.hccAside(formatRiskScore(summary.scoreDocumented)) : null;
  return (
    <DetailRow id={SECTIONS.hcc} title={WORDS.hcc} aside={aside} needsDecision={rows.some(needsDecision)}>
      {summary ? <RiskSummarySection summary={summary} /> : null}
      <ReviewRows rows={rows} decision={props.decision} texts={props.detail.texts} />
    </DetailRow>
  );
}

export function SupportedSection({ groups, detail, supported }: ReviewTabProps) {
  const findings = groups.supported;
  if (findings.length === 0) return null;
  const accepted = findings.every((finding) => finding.decided);
  const codes = findings.map((finding) => finding.code_before ?? finding.title).join(", ");
  const accept = supported.onAcceptAll ? (
    <Button size="sm" onClick={supported.onAcceptAll} pending={supported.pending}>
      {REVIEW_TEXT.supported.accept} <KeyHint shortcut="acceptSupported" />
    </Button>
  ) : null;
  const aside = accepted ? <StatusDot tone="ok">{WORDS.accepted}</StatusDot> : codes;
  return (
    <DetailRow id={SECTIONS.supported} title={WORDS.supported} aside={aside} actions={accept}>
      <ul className="m-0 list-none p-0">
        {findings.map((finding) => (
          <FindingRow key={finding.key} finding={finding} quote={quoteCheck(finding, detail.texts)} />
        ))}
      </ul>
    </DetailRow>
  );
}

export function BilledSection({ detail, permissions, billed }: ReviewTabProps) {
  const codes = latestBilled(detail.history).map(codeLabel);
  return (
    <DetailRow id={SECTIONS.billed} title={REVIEW_TEXT.billed.label} aside={codes.join(", ") || REVIEW_TEXT.billed.none}>
      <BilledCodesEditor
        noteId={detail.note.id}
        codes={codes}
        editable={permissions.decide}
        editing={billed.editing}
        onEditing={billed.onEditing}
        onSaved={billed.onSaved}
      />
    </DetailRow>
  );
}
