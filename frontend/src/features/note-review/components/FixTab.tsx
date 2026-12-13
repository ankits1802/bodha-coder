"use client";

import { useId, type ReactNode } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { InlineAlert } from "@/components/ui/InlineAlert";
import type { FixGroup } from "@/lib/api/types";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { shownChoice } from "../decisionFlow";
import { FIX_GROUPS, fixTally, fixesIn, noteFixes } from "../fixChoices";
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
  const items = noteFixes(detail);
  const tally = fixTally(items, {
    total: rows.length,
    included: rows.filter((row) => shownChoice(row.finding) === "ask").length,
    toSend: askableQuestions(detail.findings, detail.requests).length,
  });
  const tools = hasQuestionTools(detail, questions, tally.toSend);
  return (
    <div className="flex flex-col gap-8">
      {tally.total > 0 ? (
        <section aria-labelledby={headingId} className="flex flex-col gap-7">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id={headingId} className="m-0 font-display text-title font-bold tracking-headline">
              {WORDS.title}
            </h2>
            <span className="text-body text-secondary tabular-nums">{WORDS.included(tally.included, tally.total)}</span>
          </div>
          {fixes.error ? <InlineAlert tone="bad">{fixes.error}</InlineAlert> : null}
          {rows.length > 0 ? (
            <Group title={WORDS.groups.questions} count={rows.length}>
              {rows.map((row) => (
                <QuestionCard key={row.finding.key} finding={row.finding} decision={decision} texts={detail.texts} />
              ))}
            </Group>
          ) : null}
          {FIX_GROUPS.map((group: FixGroup) => {
            const shown = fixesIn(items, group);
            if (shown.length === 0) return null;
            return (
              <Group key={group} title={WORDS.groups[group]} count={shown.length}>
                {shown.map((item) => (
                  <FixRow
                    key={item.key}
                    item={item}
                    detail={detail}
                    busy={fixes.savingKey === item.key}
                    onToggle={permissions.ask ? () => fixes.toggle(item) : null}
                  />
                ))}
              </Group>
            );
          })}
        </section>
      ) : null}
      {tools ? <QuestionTools detail={detail} tools={questions} count={tally.toSend} /> : null}
      {tally.total === 0 && !tools ? <EmptyState size="sm" title={REVIEW_TEXT.nothingHere} /> : null}
    </div>
  );
}
