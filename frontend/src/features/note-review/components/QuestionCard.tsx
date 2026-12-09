import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding, NoteText } from "@/lib/api/types";
import { shownChoice } from "../decisionFlow";
import { findingStatus, markTone, quoteCheck, quoteStatus, stringList, textValue } from "../findings";
import { REVIEW_TEXT } from "../strings";
import type { DecisionProps } from "./DecidableRow";
import { DecisionControl } from "./DecisionControl";
import { DecisionOverride, OverrideStatus } from "./DecisionOverride";
import { FindingThread } from "./FindingThread";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.asking;
const CURRENT = "bg-row-selected shadow-[inset_3px_0_0_var(--color-focus)]";

const ELEMENTS: Record<string, string> = REVIEW_TEXT.level.elements;

function kindOf(finding: Finding): string {
  const element = textValue(finding.detail.level_element);
  const name = element && Object.hasOwn(ELEMENTS, element) ? ELEMENTS[element] : null;
  return name ? WORDS.levelElement(name) : findingStatus(finding).label;
}

function StatusLine({ finding, texts }: { finding: Finding; texts: NoteText[] }) {
  const check = quoteCheck(finding, texts);
  const quoted = check ? quoteStatus(check) : null;
  return (
    <span className="flex flex-wrap items-center gap-x-3.5 gap-y-1">
      <StatusDot tone="warn">{kindOf(finding)}</StatusDot>
      {quoted ? <StatusDot tone={quoted.tone}>{quoted.label}</StatusDot> : null}
      {finding.decide_again ? <StatusDot tone="warn">{REVIEW_TEXT.decideAgain}</StatusDot> : null}
    </span>
  );
}

function Choices({ options }: { options: string[] }) {
  if (options.length === 0) return null;
  return (
    <Disclosure title={WORDS.choices} aside={options.length} heading="h4" size="sm">
      <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
        {options.map((option) => (
          <li key={option} className="rounded-full border border-separator px-3 py-1 text-subhead">
            {option}
          </li>
        ))}
      </ul>
    </Disclosure>
  );
}

export function QuestionCard({ finding, decision, texts }: { finding: Finding; decision: DecisionProps; texts: NoteText[] }) {
  const { editable, savingKey, currentKey, onChoose, onPicked, prompt } = decision;
  const pending = prompt?.pending?.finding.key === finding.key ? prompt.pending : null;
  const shown = pending ? { ...finding, choice: pending.choice, decide_again: false } : finding;
  const asking = shownChoice(shown) === "ask";
  const current = editable && currentKey === finding.key;
  return (
    <li
      data-finding-key={finding.key}
      aria-current={current || undefined}
      className={`flex scroll-mt-16 scroll-mb-32 flex-col gap-2.5 rounded-panel border border-hairline px-4.5 pt-4 pb-2 transition-colors ${asking ? "bg-surface" : "bg-row-hover"} ${current ? CURRENT : ""}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className={`m-0 min-w-0 flex-[1_1_16rem] text-body-lg ${asking ? "text-label" : "text-secondary"}`}>{finding.title}</p>
        <DecisionControl finding={shown} editable={editable} busy={savingKey === finding.key} onChoose={onChoose} onPicked={onPicked} look="ask" />
      </div>
      <StatusLine finding={finding} texts={texts} />
      {finding.reasoning ? <p className="m-0 text-callout text-secondary">{finding.reasoning}</p> : null}
      <QuoteList quotes={finding.evidence} tone={markTone(finding)} />
      {pending && prompt ? (
        <DecisionOverride subject={finding.title} onConfirm={prompt.confirm} onCancel={prompt.cancel} />
      ) : (
        <OverrideStatus finding={finding} editable={editable && Boolean(prompt)} onAdd={() => prompt?.addReason(finding)} />
      )}
      <div className="flex flex-col">
        <Choices options={stringList(finding.detail.options)} />
        <FindingThread findingKey={finding.key} title={finding.title} />
      </div>
    </li>
  );
}
