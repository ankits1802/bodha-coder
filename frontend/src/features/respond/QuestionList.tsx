"use client";

import { useId, useState, type ReactNode } from "react";
import { fixRuns } from "@/components/shared/fixListing";
import { FoldChevron } from "@/components/ui/Chevron";
import { Panel } from "@/components/ui/Panel";
import type { AddendumQuestion } from "@/lib/api/types";
import { draftFor, isAnswered, type AnswerDraft, type Drafts } from "./answers";
import { QuestionCard } from "./QuestionCard";
import { RESPOND_TEXT } from "./strings";

interface QuestionListProps {
  questions: AddendumQuestion[];
  answers: Drafts;
  onAnswer: (key: string, next: AnswerDraft) => void;
}

function QuestionRun({ lead, leadId, children }: { lead: string | null; leadId: string; children: ReactNode }) {
  if (lead === null) return children;
  return (
    <div className="border-t border-hairline first:border-t-0 [&>fieldset:nth-child(2)]:border-t-0">
      <p id={leadId} className="m-0 px-inset pt-4.5 text-body-lg font-semibold">
        {lead}
      </p>
      {children}
    </div>
  );
}

export function QuestionList({ questions, answers, onAnswer }: QuestionListProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const left = questions.filter((question) => !isAnswered(draftFor(answers, question.key))).length;
  const card = (question: AddendumQuestion, leadId: string | undefined) => (
    <QuestionCard
      key={question.key}
      number={questions.indexOf(question) + 1}
      question={question}
      describedBy={leadId}
      draft={draftFor(answers, question.key)}
      onChange={(next) => onAnswer(question.key, next)}
    />
  );

  return (
    <Panel>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between gap-3 px-inset py-3.5 text-left font-sans text-body-lg font-semibold hover:bg-row-hover focus-visible:-outline-offset-2"
      >
        <span>
          {RESPOND_TEXT.questions} <span className="font-normal text-secondary">· {RESPOND_TEXT.questionsLeft(left)}</span>
        </span>
        <FoldChevron open={open} />
      </button>
      <div id={listId} hidden={!open} role="region" aria-label={RESPOND_TEXT.questions} className="border-t border-hairline">
        {fixRuns(questions, (question) => question.listing).map((run) => {
          const leadId = `${listId}-${run.items[0].key}`;
          return (
            <QuestionRun key={run.items[0].key} lead={run.lead} leadId={leadId}>
              {run.items.map((question) => card(question, run.lead === null ? undefined : leadId))}
            </QuestionRun>
          );
        })}
      </div>
    </Panel>
  );
}
