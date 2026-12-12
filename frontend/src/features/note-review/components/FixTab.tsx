"use client";

import { useId, type ReactNode } from "react";
import type { FixGroup } from "@/lib/api/types";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { shownChoice } from "../decisionFlow";
import { FIX_GROUPS, fixesIn, includedFixes } from "../fixChoices";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { FixRow } from "./FixRow";
import { QuestionCard } from "./QuestionCard";
import { QuestionTools, hasQuestionTools } from "./QuestionTools";

const WORDS = REVIEW_TEXT.fix;

function Group({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col">
      <div className="flex items-baseline justify-between gap-3 border-b border-separator pb-2">
        <h3 id={headingId} className="m-0 font-sans text-headline font-semibold">
          {title}
        </h3>
        <span className="text-subhead text-secondary tabular-nums">{count}</span>
      </div>
      <ul className="m-0 list-none border-b border-hairline p-0 [&>li:first-child>div]:border-t-0">{children}</ul>
    </section>
  );
}

export function FixTab({ detail, groups, decision, questions, permissions, fixes }: ReviewTabProps) {
  const headingId = useId();
  const rows = groups.questions;
  const asked = rows.filter((row) => shownChoice(row.finding) === "ask").length;
  const included = includedFixes(detail.fixes, fixes.leftOut).length;
  const total = rows.length + detail.fixes.length;
  const count = askableQuestions(detail.findings, detail.requests).length + included;
  const tools = hasQuestionTools(detail, questions, count);
  const toggle = (key: string) => (permissions.ask ? () => fixes.toggle(key) : null);
  return (
    <div className="flex flex-col gap-8">
      {total > 0 ? (
        <section aria-labelledby={headingId} className="flex flex-col gap-7">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id={headingId} className="m-0 font-display text-title font-bold tracking-headline">
              {WORDS.title}
            </h2>
            <span className="text-body text-secondary tabular-nums">{WORDS.included(asked + included, total)}</span>
          </div>
          {rows.length > 0 ? (
            <Group title={WORDS.groups.questions} count={rows.length}>
              {rows.map((row) => (
                <QuestionCard key={row.finding.key} finding={row.finding} decision={decision} texts={detail.texts} />
              ))}
            </Group>
          ) : null}
          {FIX_GROUPS.map((group: FixGroup) => {
            const items = fixesIn(detail.fixes, group);
            if (items.length === 0) return null;
            return (
              <Group key={group} title={WORDS.groups[group]} count={items.length}>
                {items.map((item) => (
                  <FixRow key={item.key} item={item} detail={detail} leftOut={fixes.leftOut.has(item.key)} onToggle={toggle(item.key)} />
                ))}
              </Group>
            );
          })}
        </section>
      ) : null}
      {tools ? <QuestionTools detail={detail} tools={questions} count={count} /> : null}
      {total === 0 && !tools ? <p className="m-0 py-6 text-secondary">{REVIEW_TEXT.nothingHere}</p> : null}
    </div>
  );
}
