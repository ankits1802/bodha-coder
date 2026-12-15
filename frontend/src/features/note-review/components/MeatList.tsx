"use client";

import { useId } from "react";
import { CodeChip } from "@/components/ui/CodeChip";
import { Disclosure } from "@/components/ui/Disclosure";
import type { MeatRow, MeatState } from "../cdiView";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { MajorHeading, SubHeading } from "./MajorHeading";
import { MeatMarks, MeatQuotes } from "./MeatElements";
import { NoDetail } from "./NoDetail";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.cdi;

const TONES: Record<MeatState, string> = {
  met: "text-ok-text",
  not_met: "text-bad-text",
  uncertain: "text-warn-text",
  unknown: "text-secondary",
};

function Title({ row }: { row: MeatRow }) {
  return (
    <span className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <span className="flex min-w-0 flex-wrap items-center gap-2">
        <span className="font-medium">{row.finding.title}</span>
        {row.code ? (
          <>
            {" "}
            <CodeChip code={row.code} />
          </>
        ) : null}
      </span>{" "}
      {row.elements ? <MeatMarks elements={row.elements} /> : null}
    </span>
  );
}

type RowHeading = "h3" | "h5";

function Condition({ row, heading }: { row: MeatRow; heading: RowHeading }) {
  const word = <span className={`font-medium ${TONES[row.state]}`}>{WORDS.meatStates[row.state]}</span>;
  return (
    <li data-finding-key={row.finding.key} className="scroll-mt-16 scroll-mb-32">
      <Disclosure title={<Title row={row} />} aside={word} heading={heading}>
        {row.meat ? <p className="m-0 text-body text-label-soft">{row.meat}</p> : null}
        {row.elements ? <MeatQuotes elements={row.elements} /> : null}
        <QuoteList quotes={row.finding.evidence} tone={markTone(row.finding)} />
        {row.meat || row.elements || row.finding.evidence.length > 0 ? null : <NoDetail />}
      </Disclosure>
    </li>
  );
}

function MeatConditions({ rows, heading }: { rows: MeatRow[]; heading: RowHeading }) {
  return (
    <ul aria-label={WORDS.meatLabel} className="m-0 list-none border-b border-hairline p-0">
      {rows.map((row) => (
        <Condition key={row.finding.key} row={row} heading={heading} />
      ))}
    </ul>
  );
}

export function MeatList({ rows }: { rows: MeatRow[] }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <MajorHeading id={headingId} aside={WORDS.meatAcross}>
        {WORDS.meat}
      </MajorHeading>
      <MeatConditions rows={rows} heading="h3" />
    </section>
  );
}

export function MeatAmongQuestions({ rows }: { rows: MeatRow[] }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <SubHeading id={headingId} as="h4">
          {WORDS.meat}
        </SubHeading>
        <span className="text-subhead text-secondary">{WORDS.meatAcross}</span>
      </div>
      <MeatConditions rows={rows} heading="h5" />
    </section>
  );
}
