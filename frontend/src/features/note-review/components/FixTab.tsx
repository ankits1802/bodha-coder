"use client";

import { useId } from "react";
import { FIX_ORDER } from "@/components/shared/fixOrder";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { EmptyState } from "@/components/ui/EmptyState";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { meatRows } from "../cdiView";
import { shownChoice } from "../decisionFlow";
import { fixTally, noteFixes, type FixTally } from "../fixChoices";
import { hasProviderNotes, providerNotes } from "../fixSections";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { FixGroupFor } from "./FixGroups";
import { MAJOR_HEADING } from "./MajorHeading";
import { ProviderCodeCard } from "./ProviderCodeCard";
import { QuestionTools, hasQuestionTools } from "./QuestionTools";

const WORDS = REVIEW_TEXT.fix;

interface FixHeaderProps extends Pick<ReviewTabProps, "detail" | "onEditCodes"> {
  headingId: string;
  tally: FixTally;
}

function FixHeader({ headingId, tally, detail, onEditCodes }: FixHeaderProps) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
      <div className="flex min-w-0 flex-col gap-1.5">
        <h2 id={headingId} className={MAJOR_HEADING}>
          {WORDS.title}
        </h2>
        {tally.total > 0 ? <span className="text-body text-secondary tabular-nums">{WORDS.included(tally.included, tally.total)}</span> : null}
      </div>
      <ProviderCodeCard detail={detail} onAdd={onEditCodes} />
    </div>
  );
}

export function FixTab(props: ReviewTabProps) {
  const { detail, groups, questions, fixes } = props;
  const headingId = useId();
  const rows = groups.questions;
  const tally = fixTally(noteFixes(detail), {
    total: rows.length,
    included: rows.filter((row) => shownChoice(row.finding) === "ask").length,
    toSend: askableQuestions(detail.findings, detail.requests).length,
  });
  const tools = hasQuestionTools(detail, questions, tally.toSend);
  const listed = tally.total > 0 || hasProviderNotes(providerNotes(detail)) || meatRows(detail.findings).length > 0;
  return (
    <div className="flex flex-col gap-8">
      {listed ? (
        <section aria-labelledby={headingId} className="flex flex-col gap-7">
          <FixHeader headingId={headingId} tally={tally} detail={detail} onEditCodes={props.onEditCodes} />
          {fixes.error ? <InlineAlert tone="bad">{fixes.error}</InlineAlert> : null}
          <div className="flex flex-col gap-3">
            {FIX_ORDER.map((section) => (
              <FixGroupFor key={section} section={section} props={props} />
            ))}
          </div>
        </section>
      ) : null}
      {tools ? <QuestionTools detail={detail} tools={questions} count={tally.toSend} /> : null}
      {!listed && !tools ? <EmptyState size="sm" title={REVIEW_TEXT.nothingHere} /> : null}
    </div>
  );
}
