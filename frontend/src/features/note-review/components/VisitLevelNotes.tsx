import type { ReactNode } from "react";
import type { Finding } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { supportedBecause, type VisitLevel } from "../visitLevel";

const WORDS = REVIEW_TEXT.level;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <h4 className="m-0 font-sans text-caption font-semibold text-secondary">{title}</h4>
      {children}
    </div>
  );
}

function Lines({ items }: { items: string[] }) {
  return (
    <ul className="m-0 flex flex-col gap-0.5 pl-4.5 text-callout text-secondary">
      {items.map((item, index) => (
        <li key={`${index}-${item}`}>{item}</li>
      ))}
    </ul>
  );
}

function Lead({ level, em }: { level: VisitLevel; em: Pick<Finding, "code_before" | "code_after" | "reasoning"> }) {
  if (level.verdict === "upcoded" && level.recommendation) {
    return <p className="m-0 text-callout text-secondary">{level.recommendation}</p>;
  }
  if (level.verdict === "upcoded" && em.code_before && level.gaps.length > 0) {
    return (
      <Section title={WORDS.needsOneOf(em.code_before)}>
        <Lines items={level.gaps.map((gap) => WORDS.needsTogether(gap.needs))} />
      </Section>
    );
  }
  if (level.verdict === "downcoded" && em.code_after && em.reasoning) {
    return <p className="m-0 text-callout text-secondary">{WORDS.supportsBecause(em.code_after, supportedBecause(em.reasoning))}</p>;
  }
  return em.reasoning ? <p className="m-0 text-callout text-secondary">{em.reasoning}</p> : null;
}

export function VisitLevelNotes({ level, em }: { level: VisitLevel; em: Pick<Finding, "code_before" | "code_after" | "reasoning"> }) {
  const blocked = level.blocked;
  const reasons = WORDS.reasons;
  return (
    <div className="flex flex-col gap-3">
      <Lead level={level} em={em} />
      {level.rail ? <p className="m-0 text-callout text-secondary">{WORDS.rails[level.rail.kind](level.rail.code)}</p> : null}
      {blocked ? <p className="m-0 text-callout text-secondary">{WORDS.blocked[blocked.reason](blocked.code)}</p> : null}
      {level.notCounted.length > 0 ? (
        <Section title={WORDS.notCounted}>
          <Lines items={level.notCounted.map((item) => WORDS.notCountedItem(item.label, reasons[item.reason] ?? item.reason))} />
        </Section>
      ) : null}
      {level.dropped.length > 0 ? (
        <Section title={WORDS.dropped}>
          <Lines items={level.dropped.map((item) => WORDS.droppedItem(item.item, item.quote))} />
        </Section>
      ) : null}
      {level.checklist.length > 0 ? (
        <Section title={WORDS.checklist}>
          <Lines items={level.checklist.map((item) => WORDS.checklistItem(item.table, item.item, WORDS.marks[item.mark] ?? item.mark))} />
        </Section>
      ) : null}
    </div>
  );
}
