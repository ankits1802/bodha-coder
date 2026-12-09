"use client";

import { useId } from "react";
import { shownChoice } from "../decisionFlow";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { QuestionCard } from "./QuestionCard";
import { QuestionTools, hasQuestionTools } from "./QuestionTools";
import { SectionLabel } from "./SectionLabel";

export function QuestionsTab({ detail, groups, decision, questions }: Pick<ReviewTabProps, "detail" | "groups" | "decision" | "questions">) {
  const headingId = useId();
  const rows = groups.questions;
  const asked = rows.filter((row) => shownChoice(row.finding) === "ask").length;
  const tools = hasQuestionTools(detail, questions);
  return (
    <div className="flex flex-col gap-8">
      {rows.length > 0 ? (
        <section aria-labelledby={headingId} className="flex flex-col gap-3">
          <SectionLabel id={headingId}>{REVIEW_TEXT.asking.count(asked, rows.length)}</SectionLabel>
          <ul className="m-0 flex list-none flex-col gap-3 p-0">
            {rows.map((row) => (
              <QuestionCard key={row.finding.key} finding={row.finding} decision={decision} texts={detail.texts} />
            ))}
          </ul>
        </section>
      ) : null}
      {tools ? <QuestionTools detail={detail} tools={questions} /> : null}
      {rows.length === 0 && !tools ? <p className="m-0 py-6 text-secondary">{REVIEW_TEXT.nothingHere}</p> : null}
    </div>
  );
}
