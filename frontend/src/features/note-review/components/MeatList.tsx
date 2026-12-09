"use client";

import { useId, useState, type ReactNode } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { CodeChip } from "@/components/ui/CodeChip";
import { hasRatedElements, type MeatRow, type MeatState } from "../cdiView";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { StateMark, type MarkState } from "./CheckList";
import { MeatMarks, MeatQuotes } from "./MeatElements";
import { QuoteList } from "./QuoteButton";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.cdi;

const STATES: Record<MeatState, { icon: MarkState; tone: string }> = {
  met: { icon: "pass", tone: "text-ok-text" },
  not_met: { icon: "fail", tone: "text-bad-text" },
  uncertain: { icon: "warn", tone: "text-warn-text" },
  unknown: { icon: "none", tone: "text-secondary" },
};

const HEADER = "flex flex-wrap items-center justify-between gap-x-4 gap-y-1";

function Header({ row, after = null }: { row: MeatRow; after?: ReactNode }) {
  return (
    <>
      <span className="flex flex-wrap items-center gap-2">
        <span className="text-body-lg">{row.finding.title}</span>
        {row.code ? (
          <>
            {" "}
            <CodeChip code={row.code} />
          </>
        ) : null}
      </span>{" "}
      <span className="flex items-center gap-2.5">
        <span className={`text-subhead ${STATES[row.state].tone}`}>{WORDS.meatStates[row.state]}</span>
        {after}
      </span>
    </>
  );
}

function Condition({ row }: { row: MeatRow }) {
  const [open, setOpen] = useState(false);
  const quotesId = useId();
  const rated = hasRatedElements(row.elements) ? row.elements : null;
  return (
    <li data-finding-key={row.finding.key} className="flex scroll-mt-16 scroll-mb-32 gap-3 border-t border-hairline px-1 py-3.5 first:border-t-0">
      <StateMark state={STATES[row.state].icon} />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        {rated ? (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={quotesId}
            onClick={() => setOpen(!open)}
            className={`${HEADER} w-full cursor-pointer rounded-control border-0 bg-transparent p-0 text-left text-label`}
          >
            <Header row={row} after={<Chevron direction={open ? "down" : "right"} />} />
          </button>
        ) : (
          <div className={HEADER}>
            <Header row={row} />
          </div>
        )}
        {row.elements ? <MeatMarks elements={row.elements} /> : null}
        {rated ? <MeatQuotes id={quotesId} elements={rated} open={open} /> : null}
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
