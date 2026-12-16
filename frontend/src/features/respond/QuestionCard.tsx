"use client";

import { useId } from "react";
import { listedWords } from "@/components/shared/fixListing";
import { Field } from "@/components/ui/Field";
import { TextArea } from "@/components/ui/Input";
import { RadioOption } from "@/components/ui/RadioOption";
import type { AddendumQuestion } from "@/lib/api/types";
import { OTHER_ANSWER } from "@/lib/questionAnswers";
import {
  isNotApplicable,
  isOpenQuestion,
  markedNotApplicable,
  needsComment,
  offersNotApplicable,
  openAnswer,
  type AnswerDraft,
} from "./answers";
import { RESPOND_TEXT } from "./strings";

const CARD = "m-0 flex min-w-0 flex-col gap-2 border-0 border-t border-hairline px-inset py-4.5 first:border-t-0";

interface QuestionCardProps {
  number: number;
  question: AddendumQuestion;
  describedBy?: string;
  draft: AnswerDraft;
  onChange: (draft: AnswerDraft) => void;
}

function NotApplicable({ draft, onChange }: Pick<QuestionCardProps, "draft" | "onChange">) {
  return (
    <label className="mt-1 flex cursor-pointer items-center gap-3 self-start text-body">
      <input
        type="checkbox"
        checked={isNotApplicable(draft)}
        onChange={(event) => onChange(markedNotApplicable(draft, event.target.checked))}
        className="size-5 flex-none accent-label"
      />
      {RESPOND_TEXT.notApplicable}
    </label>
  );
}

function OpenAnswer({ question, draft, onChange }: Pick<QuestionCardProps, "question" | "draft" | "onChange">) {
  const skipped = isNotApplicable(draft);
  return (
    <>
      {offersNotApplicable(question) ? <NotApplicable draft={draft} onChange={onChange} /> : null}
      <Field label={skipped ? RESPOND_TEXT.reason : RESPOND_TEXT.otherAnswer} optional={skipped ? RESPOND_TEXT.optional : undefined} className="mt-2">
        {(control) => (
          <TextArea {...control} required={!skipped} value={draft.comment} onChange={(event) => onChange(openAnswer(event.target.value, draft))} />
        )}
      </Field>
    </>
  );
}

function QuestionTop({ number, question }: Pick<QuestionCardProps, "number" | "question">) {
  return (
    <>
      <legend className="float-left mb-1 w-full p-0 text-body-lg font-semibold">
        {number}. {listedWords(question, question.text)}
      </legend>
      {question.detail ? <p className="m-0 text-body text-label-soft">{question.detail}</p> : null}
      <QuestionContext question={question} />
    </>
  );
}

function QuestionContext({ question }: { question: AddendumQuestion }) {
  return (
    <>
      {question.section ? <p className="m-0 text-footnote text-secondary">{RESPOND_TEXT.section(question.section)}</p> : null}
      {question.context.map((quote) => (
        <p key={quote} className="m-0 text-subhead text-secondary">
          {RESPOND_TEXT.quoted(quote)}
        </p>
      ))}
    </>
  );
}

export function QuestionCard({ number, question, describedBy, draft, onChange }: QuestionCardProps) {
  const name = useId();
  const other = draft.choice === OTHER_ANSWER;
  if (isOpenQuestion(question)) {
    return (
      <fieldset aria-describedby={describedBy} className={CARD}>
        <QuestionTop number={number} question={question} />
        <OpenAnswer question={question} draft={draft} onChange={onChange} />
      </fieldset>
    );
  }
  return (
    <fieldset aria-describedby={describedBy} className={CARD}>
      <QuestionTop number={number} question={question} />
      <div className="mt-1 flex flex-col gap-2">
        {question.options.map((option) => (
          <RadioOption
            key={option}
            name={name}
            value={option}
            checked={draft.choice === option}
            onSelect={() => onChange({ ...draft, choice: option })}
          >
            {option}
          </RadioOption>
        ))}
      </div>
      <Field
        label={other ? RESPOND_TEXT.otherAnswer : RESPOND_TEXT.comment}
        optional={other ? undefined : RESPOND_TEXT.optional}
        error={needsComment(draft) ? RESPOND_TEXT.otherRequired : null}
        className="mt-2"
      >
        {(control) => (
          <TextArea
            {...control}
            required={other}
            value={draft.comment}
            onChange={(event) => onChange({ ...draft, comment: event.target.value })}
          />
        )}
      </Field>
    </fieldset>
  );
}
