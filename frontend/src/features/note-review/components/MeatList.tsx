import { useId } from "react";
import { CodeChip } from "@/components/ui/CodeChip";
import type { MeatRow, MeatState } from "../cdiView";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { StateMark, type MarkState } from "./CheckList";
import { QuoteList } from "./QuoteButton";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.cdi;

const STATES: Record<MeatState, { icon: MarkState; tone: string }> = {
  met: { icon: "pass", tone: "text-ok-text" },
  not_met: { icon: "fail", tone: "text-bad-text" },
  uncertain: { icon: "warn", tone: "text-warn-text" },
  unknown: { icon: "none", tone: "text-secondary" },
};

function Condition({ row }: { row: MeatRow }) {
  const state = STATES[row.state];
  return (
    <li data-finding-key={row.finding.key} className="flex scroll-mt-16 scroll-mb-32 gap-3 border-t border-hairline px-1 py-3.5 first:border-t-0">
      <StateMark state={state.icon} />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-body-lg">{row.finding.title}</span>
            {row.code ? <CodeChip code={row.code} /> : null}
          </span>
          <span className={`text-subhead ${state.tone}`}>{WORDS.meatStates[row.state]}</span>
        </div>
        {row.meat ? <p className="m-0 text-callout text-secondary">{row.meat}</p> : null}
        <QuoteList quotes={row.finding.evidence} tone={markTone(row.finding)} />
      </div>
    </li>
  );
}

export function MeatList({ rows }: { rows: MeatRow[] }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <SectionLabel id={headingId}>{WORDS.meat}</SectionLabel>
      <ul aria-label={WORDS.meatLabel} className="m-0 list-none border-b border-hairline p-0">
        {rows.map((row) => (
          <Condition key={row.finding.key} row={row} />
        ))}
      </ul>
    </section>
  );
}
