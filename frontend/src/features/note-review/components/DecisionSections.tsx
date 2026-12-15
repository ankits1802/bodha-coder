import { useId } from "react";
import { KeyHint } from "@/components/shared/shortcuts/KeyHint";
import { Button } from "@/components/ui/Button";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteText } from "@/lib/api/types";
import { codeLabel, formatRiskScore, latestBilled, quoteCheck, riskSummary } from "../findings";
import { needsDecision, type ReviewRow } from "../reviewList";
import { BILLED_ROW, SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { BilledCodesEditor } from "./BilledCodesEditor";
import { DecidableRow, type DecisionProps } from "./DecidableRow";
import { DetailRow } from "./DetailRow";
import { FindingRow } from "./FindingRow";
import { WordingBlock } from "./GuidanceRows";
import { MajorHeading } from "./MajorHeading";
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

interface DecidedSectionProps {
  title: string;
  rows: ReviewRow[];
  aside: (deciding: number) => string;
  props: ReviewTabProps;
  whyAbove?: boolean;
}

function DecidedSection({ title, rows, aside, props, whyAbove = false }: DecidedSectionProps) {
  const headingId = useId();
  const deciding = rows.filter(needsDecision).length;
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <MajorHeading id={headingId} aside={deciding > 0 ? aside(deciding) : null}>
        {title}
      </MajorHeading>
      <ReviewRows rows={rows} decision={props.decision} texts={props.detail.texts} whyAbove={whyAbove} />
    </section>
  );
}

export function ChangesSection(props: ReviewTabProps) {
  const rows = props.groups.changes;
  if (rows.length === 0) return null;
  return <DecidedSection title={WORDS.changes} rows={rows} aside={REVIEW_TEXT.blockers.tab} props={props} whyAbove />;
}

export function DocumentedSection(props: ReviewTabProps) {
  const rows = props.groups.documented;
  if (rows.length === 0) return null;
  return <DecidedSection title={REVIEW_TEXT.cdi.documented} rows={rows} aside={REVIEW_TEXT.cdi.toDecide} props={props} whyAbove />;
}

export function RiskSection(props: ReviewTabProps) {
  const rows = props.groups.hcc;
  const summary = riskSummary(props.detail.findings);
  if (rows.length === 0 && summary === null) return null;
  const aside = summary?.available ? WORDS.hccAside(formatRiskScore(summary.scoreDocumented)) : null;
  return (
    <DetailRow id={SECTIONS.hcc} title={WORDS.hcc} aside={aside} needsDecision={rows.some(needsDecision)} defaultOpen>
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
    <DetailRow id={SECTIONS.supported} title={WORDS.supported} aside={aside} actions={accept} defaultOpen>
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
    <div data-finding-key={BILLED_ROW} className="scroll-mt-16 scroll-mb-32">
      <DetailRow id={SECTIONS.billed} title={REVIEW_TEXT.billed.label} aside={codes.join(", ") || REVIEW_TEXT.billed.none} defaultOpen>
        <BilledCodesEditor
          noteId={detail.note.id}
          codes={codes}
          editable={permissions.decide}
          editing={billed.editing}
          onEditing={billed.onEditing}
          onSaved={billed.onSaved}
        />
      </DetailRow>
    </div>
  );
}
