"use client";

import { useId } from "react";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { EmptyState } from "@/components/ui/EmptyState";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { missingVisitCode } from "../billedCode";
import { shownChoice } from "../decisionFlow";
import { fixTally, noteFixes, type FixTally } from "../fixChoices";
import { FIX_SECTIONS, hasProviderNotes, providerNotes } from "../fixSections";
import { useSection } from "../openSections";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { FixMessage } from "./FixMessage";
import { FixNotes } from "./FixNotes";
import { FixRow } from "./FixRow";
import { MAJOR_HEADING } from "./MajorHeading";
import { ProviderCodeCard } from "./ProviderCodeCard";
import { QuestionCard } from "./QuestionCard";
import { RequestList } from "./RequestList";

const WORDS = REVIEW_TEXT.fix;

type FixView = "items" | "message";

const VIEWS = [
  { value: "items" as const, label: WORDS.items },
  { value: "message" as const, label: WORDS.message },
];

interface FixHeaderProps {
  headingId: string;
  tally: FixTally;
  view: FixView;
  onView: (view: FixView) => void;
}

function FixHeader({ headingId, tally, view, onView }: FixHeaderProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <div className="flex min-w-0 flex-col">
        <h2 id={headingId} className={MAJOR_HEADING}>
          {WORDS.title}
        </h2>
        {tally.total > 0 ? <span className="text-body text-secondary tabular-nums">{WORDS.included(tally.included, tally.total)}</span> : null}
      </div>
      {tally.total > 0 ? <SegmentedControl label={WORDS.show} value={view} segments={VIEWS} onChange={onView} /> : null}
    </div>
  );
}

function FixItems({ detail, groups, decision, fixes, permissions }: ReviewTabProps) {
  return (
    <ul aria-label={WORDS.items} className="m-0 list-none border-b border-hairline p-0">
      {noteFixes(detail).map((item) => (
        <FixRow key={item.key} item={item} detail={detail} busy={fixes.savingKey === item.key} onToggle={permissions.ask ? () => fixes.toggle(item) : null} />
      ))}
      {groups.questions.map((row) => (
        <QuestionCard key={row.finding.key} finding={row.finding} decision={decision} texts={detail.texts} />
      ))}
    </ul>
  );
}

function tallyOf({ detail, groups }: Pick<ReviewTabProps, "detail" | "groups">): FixTally {
  return fixTally(noteFixes(detail), {
    total: groups.questions.length,
    included: groups.questions.filter((row) => shownChoice(row.finding) === "ask").length,
    toSend: askableQuestions(detail.findings, detail.requests).length,
  });
}

export function FixTab(props: ReviewTabProps) {
  const { detail, requests, fixes } = props;
  const headingId = useId();
  const [asItems, setAsItems] = useSection(FIX_SECTIONS.items, true);
  const tally = tallyOf(props);
  const notes = providerNotes(detail);
  const missing = tally.total > 0 || missingVisitCode(detail) !== null;
  const empty = !missing && !hasProviderNotes(notes) && detail.requests.length === 0;
  return (
    <div className="flex flex-col gap-7">
      {missing ? (
        <section aria-labelledby={headingId} className="flex flex-col gap-3.5">
          <FixHeader headingId={headingId} tally={tally} view={asItems ? "items" : "message"} onView={(view) => setAsItems(view === "items")} />
          <ProviderCodeCard detail={detail} onAdd={props.onEditCodes} />
          {fixes.error ? <InlineAlert tone="bad">{fixes.error}</InlineAlert> : null}
          {tally.total > 0 ? asItems ? <FixItems {...props} /> : <FixMessage detail={detail} /> : null}
        </section>
      ) : null}
      {hasProviderNotes(notes) ? <FixNotes notes={notes} /> : null}
      {detail.requests.length > 0 ? <RequestList noteId={detail.note.id} requests={detail.requests} controls={requests} /> : null}
      {empty ? <EmptyState size="sm" title={REVIEW_TEXT.nothingHere} /> : null}
    </div>
  );
}
