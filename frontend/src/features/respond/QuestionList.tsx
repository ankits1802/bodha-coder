"use client";

import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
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

export function QuestionList({ questions, answers, onAnswer }: QuestionListProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const left = questions.filter((question) => !isAnswered(draftFor(answers, question.key))).length;

  return (
    <Panel>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left font-sans text-body-lg font-semibold hover:bg-row-hover focus-visible:-outline-offset-2"
      >
        <span>
          {RESPOND_TEXT.questions}
          <span className="font-normal text-secondary"> · {RESPOND_TEXT.questionsLeft(left)}</span>
        </span>
        <Chevron direction={open ? "down" : "right"} />
      </button>
      <div id={listId} hidden={!open} role="region" aria-label={RESPOND_TEXT.questions} className="border-t border-hairline">
        {questions.map((question, index) => (
          <QuestionCard
            key={question.key}
            number={index + 1}
            question={question}
            draft={draftFor(answers, question.key)}
            onChange={(next) => onAnswer(question.key, next)}
          />
        ))}
      </div>
    </Panel>
  );
}
