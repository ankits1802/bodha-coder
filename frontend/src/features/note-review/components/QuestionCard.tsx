import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Choice, Finding, NoteText } from "@/lib/api/types";
import { shownChoice } from "../decisionFlow";
import { choiceLabel, findingStatus, markTone, quoteCheck, quoteStatus, stringList, textValue } from "../findings";
import { REVIEW_TEXT } from "../strings";
import type { DecisionProps } from "./DecidableRow";
import { DecisionOverride, OverrideStatus } from "./DecisionOverride";
import { FindingThread } from "./FindingThread";
import { CURRENT_ROW } from "./FindingRow";
import { IncludeOrLeave, LeaveOut, LeftOutWord } from "./LeaveOut";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.asking;

const ELEMENTS: Record<string, string> = REVIEW_TEXT.level.elements;

function kindOf(finding: Finding): string {
  const element = textValue(finding.detail.level_element);
  const name = element && Object.hasOwn(ELEMENTS, element) ? ELEMENTS[element] : null;
  return name ? WORDS.levelElement(name) : findingStatus(finding).label;
}

function Title({ finding, texts, asking }: { finding: Finding; texts: NoteText[]; asking: boolean }) {
  const check = quoteCheck(finding, texts);
  const quoted = check ? quoteStatus(check) : null;
  return (
    <span className="flex flex-col gap-1">
      <span className={`font-medium ${asking ? "text-label" : "text-secondary"}`}>{finding.title}</span>{" "}
      <span className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-subhead text-secondary">
        <span>{kindOf(finding)}</span>
        {quoted ? <StatusDot tone={quoted.tone}>{quoted.label}</StatusDot> : null}
        {finding.decide_again ? <StatusDot tone="warn">{REVIEW_TEXT.decideAgain}</StatusDot> : null}
      </span>
    </span>
  );
}

function Choices({ options }: { options: string[] }) {
  if (options.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5">
      <h5 className="m-0 font-sans text-caption font-semibold text-secondary">{WORDS.choices}</h5>
      <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
        {options.map((option) => (
          <li key={option} className="rounded-full border border-separator px-3 py-1 text-subhead">
            {option}
          </li>
        ))}
      </ul>
    </div>
  );
}

function QuestionToggle({ finding, shown, decision }: { finding: Finding; shown: Finding; decision: DecisionProps }) {
  const { editable, savingKey, onChoose, onPicked } = decision;
  const [include, leave] = finding.allowed;
  const choice = shownChoice(shown);
  const leftOut = choice !== null && choice !== include;
  const keepLabel = leftOut && choice === "keep" && finding.code_before ? choiceLabel(finding, choice) : null;
  const busy = savingKey === finding.key;
  const pick = (next: Choice) => {
    onChoose(finding, next);
    onPicked(finding, next);
  };
  if (!editable || !include || !leave) return leftOut ? <LeftOutWord label={keepLabel ?? undefined} /> : null;
  if (choice === null) return <IncludeOrLeave text={finding.title} busy={busy} onInclude={() => pick(include)} onLeave={() => pick(leave)} />;
  return (
    <span className="flex flex-none items-center gap-2">
      {keepLabel ? <LeftOutWord label={keepLabel} /> : null}
      <LeaveOut text={finding.title} leftOut={leftOut} busy={busy} onToggle={() => pick(leftOut ? include : leave)} />
    </span>
  );
}

export function QuestionCard({ finding, decision, texts }: { finding: Finding; decision: DecisionProps; texts: NoteText[] }) {
  const { editable, currentKey, prompt } = decision;
  const pending = prompt?.pending?.finding.key === finding.key ? prompt.pending : null;
  const shown = pending ? { ...finding, choice: pending.choice, decide_again: false } : finding;
  const choice = shownChoice(shown);
  const leftOut = choice !== null && choice !== finding.allowed[0];
  const current = editable && currentKey === finding.key;
  const toggle = <QuestionToggle finding={finding} shown={shown} decision={decision} />;
  return (
    <li data-finding-key={finding.key} aria-current={current || undefined} className={`scroll-mt-16 scroll-mb-32 transition-colors ${current ? CURRENT_ROW : ""}`}>
      <Disclosure title={<Title finding={finding} texts={texts} asking={!leftOut} />} actions={toggle} heading="h4">
        {finding.reasoning ? <p className="m-0 text-body text-label-soft">{finding.reasoning}</p> : null}
        <QuoteList quotes={finding.evidence} tone={markTone(finding)} />
        <Choices options={stringList(finding.detail.options)} />
      </Disclosure>
      <div className="flex flex-col px-1 pb-2 empty:hidden">
        {pending && prompt ? (
          <DecisionOverride subject={finding.title} onConfirm={prompt.confirm} onCancel={prompt.cancel} />
        ) : (
          <OverrideStatus finding={finding} editable={editable && Boolean(prompt)} onAdd={() => prompt?.addReason(finding)} />
        )}
        <FindingThread findingKey={finding.key} title={finding.title} />
      </div>
    </li>
  );
}
