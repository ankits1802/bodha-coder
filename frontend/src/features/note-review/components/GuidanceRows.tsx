import { CodeChange } from "@/components/ui/CodeChange";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding } from "@/lib/api/types";
import { priorityTone } from "../cdiView";
import { markTone, patternSource, severityTone, textValue } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { DetailRow } from "./DetailRow";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.wording;

function WordingAdvice({ gap }: { gap: Finding }) {
  const recommendation = textValue(gap.detail.recommendation);
  const suggested = textValue(gap.detail.suggested_text);
  return (
    <>
      {recommendation ? <span className="text-callout">{recommendation}</span> : null}
      {suggested ? (
        <figure className="m-0 rounded-field bg-muted-panel px-3.5 py-2.5">
          <figcaption className="text-caption text-secondary">{WORDS.suggested}</figcaption>
          <p className="m-0 whitespace-pre-wrap">{suggested}</p>
        </figure>
      ) : null}
    </>
  );
}

export function WordingBlock({ gap }: { gap: Finding }) {
  const current = gap.evidence[0];
  return (
    <div className="flex flex-col gap-1.5">
      {current ? (
        <span className="text-callout text-secondary">
          {WORDS.current} <q>{current}</q>
        </span>
      ) : null}
      <WordingAdvice gap={gap} />
    </div>
  );
}

export function AuditRow({ finding, needsDecision }: { finding: Finding; needsDecision: boolean }) {
  const source = patternSource(finding);
  const title = (
    <span className="flex flex-col">
      {source ? (
        <>
          <span className="text-footnote text-secondary">{REVIEW_TEXT.audit.sources[source]}</span>{" "}
        </>
      ) : null}
      <span>{finding.title}</span>
    </span>
  );
  const severity = finding.severity ? <StatusDot tone={severityTone(finding.severity)}>{REVIEW_TEXT.audit.severity(finding.severity)}</StatusDot> : null;
  return (
    <div data-finding-key={finding.key} className="scroll-mt-16 scroll-mb-32">
      <DetailRow id={finding.key} title={title} aside={severity} needsDecision={needsDecision} heading="h4">
        {finding.reasoning ? <p className="m-0 text-body leading-relaxed text-label-soft">{finding.reasoning}</p> : null}
        <QuoteList quotes={finding.evidence} tone={markTone(finding)} />
      </DetailRow>
    </div>
  );
}

export function GapRow({ gap }: { gap: Finding }) {
  const priority = gap.severity ? <StatusDot tone={priorityTone(gap.severity)}>{gap.severity}</StatusDot> : null;
  const title = (
    <span className="flex flex-col gap-0.5">
      <span className="font-medium">{gap.title}</span>
      {gap.reasoning ? (
        <span aria-hidden="true" className="line-clamp-1 text-body text-secondary">
          {gap.reasoning}
        </span>
      ) : null}
    </span>
  );
  return (
    <div data-finding-key={gap.key} className="scroll-mt-16 scroll-mb-32">
      <DetailRow id={gap.key} title={title} aside={priority}>
        <CodeChange before={gap.code_before} after={gap.code_after} addedLabel={REVIEW_TEXT.addedCode} changedLabel={REVIEW_TEXT.changedCode} />
        {gap.reasoning ? <p className="m-0 text-body leading-relaxed text-label-soft">{gap.reasoning}</p> : null}
        <QuoteList quotes={gap.evidence} tone={markTone(gap)} />
        <WordingAdvice gap={gap} />
        {gap.severity ? <span className="text-footnote text-secondary">{WORDS.priority(gap.severity)}</span> : null}
      </DetailRow>
    </div>
  );
}
