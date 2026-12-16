"use client";

import { useId } from "react";
import { ruleTitle } from "@/components/shared/project-rules/ruleWords";
import { Button } from "@/components/ui/Button";
import { CheckMark } from "@/components/ui/CheckMark";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteRule, NoteRuleStatus } from "@/lib/api/types";
import { RULES_SECTION, orderedRules } from "../noteRules";
import { useQuoteFocus } from "../quoteFocus";
import { REVIEW_TEXT } from "../strings";
import { MAJOR_SECTION_SCROLL, MajorHeading } from "./MajorHeading";

const WORDS = REVIEW_TEXT.rules;

export function RuleStanding({ status }: { status: NoteRuleStatus }) {
  const word = WORDS.status[status];
  if (status === "flagged") {
    return (
      <StatusDot tone="bad" className="flex-none">
        {word}
      </StatusDot>
    );
  }
  if (status === "met") {
    return (
      <span className="flex flex-none items-center gap-1.5 text-subhead text-ok-text">
        <CheckMark />
        {word}
      </span>
    );
  }
  return <span className="flex-none text-subhead text-secondary">{word}</span>;
}

function RuleQuote({ quote, title }: { quote: string; title: string }) {
  const focus = useQuoteFocus();
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
      <span className="text-footnote text-secondary">“{quote}”</span>
      {focus ? (
        <Button size="sm" variant="plain" aria-label={WORDS.showInNoteLabel(title)} aria-pressed={focus.focused === quote} onClick={() => focus.focus(quote)}>
          {WORDS.showInNote}
        </Button>
      ) : null}
    </span>
  );
}

function RuleLine({ rule }: { rule: NoteRule }) {
  const title = ruleTitle(rule);
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 border-t border-hairline py-3 first:border-t-0">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <h3 className="m-0 font-sans text-body font-normal text-label">{title}</h3>
        {rule.quote ? <RuleQuote quote={rule.quote} title={title} /> : null}
      </div>
      <RuleStanding status={rule.status} />
    </li>
  );
}

export function RulesSection({ rules }: { rules: readonly NoteRule[] }) {
  const headingId = useId();
  if (rules.length === 0) return null;
  return (
    <section id={RULES_SECTION} tabIndex={-1} aria-labelledby={headingId} className={`flex flex-col gap-3 border-t border-separator pt-8 ${MAJOR_SECTION_SCROLL}`}>
      <MajorHeading id={headingId}>{WORDS.title}</MajorHeading>
      <ul className="m-0 list-none border-b border-hairline p-0">
        {orderedRules(rules).map((rule) => (
          <RuleLine key={rule.id} rule={rule} />
        ))}
      </ul>
    </section>
  );
}
