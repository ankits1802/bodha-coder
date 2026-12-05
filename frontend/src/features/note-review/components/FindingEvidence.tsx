import type { Finding } from "@/lib/api/types";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { QuoteList } from "./QuoteButton";

export function FindingEvidence({ finding }: { finding: Finding }) {
  if (finding.kind === "em" || finding.evidence.length === 0) return null;
  return (
    <section aria-label={REVIEW_TEXT.evidenceFor(finding.title)} className="flex flex-col gap-1.5">
      <h4 className="m-0 font-sans text-caption font-semibold text-tertiary">{REVIEW_TEXT.evidence}</h4>
      <QuoteList quotes={finding.evidence} tone={markTone(finding)} />
    </section>
  );
}
