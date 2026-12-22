import { StatusDot } from "@/components/ui/StatusDot";
import type { Choice, Finding, NoteText } from "@/lib/api/types";
import { shownChoice } from "../decisionFlow";
import { choiceLabel, findingStatus, markTone, quoteCheck, quoteStatus, stringList, textValue } from "../findings";
import { quoted } from "../fixWords";
import { REVIEW_TEXT } from "../strings";
import type { DecisionProps } from "./DecidableRow";
import { DecisionOverride, OverrideStatus } from "./DecisionOverride";
import { FindingThread } from "./FindingThread";
import { FixLine } from "./FixLine";
import { LeaveOut, LeftOutWord } from "./LeaveOut";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.asking;

const ELEMENTS: Record<string, string> = REVIEW_TEXT.level.elements;

function kindOf(finding: Finding): string {
  const element = textValue(finding.detail.level_element);
  const name = element && Object.hasOwn(ELEMENTS, element) ? ELEMENTS[element] : null;
  return name ? WORDS.levelElement(name) : findingStatus(finding).label;
}

function Marks({ finding, texts }: { finding: Finding; texts: NoteText[] }) {
  const check = quoteCheck(finding, texts);
  const status = check ? quoteStatus(check) : null;
  if (!status && !finding.decide_again) return null;
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-subhead text-secondary">
      {status ? <StatusDot tone={status.tone}>{status.label}</StatusDot> : null}
      {finding.decide_again ? <StatusDot tone="warn">{REVIEW_TEXT.decideAgain}</StatusDot> : null}
    </span>
  );
}

function Choices({ options }: { options: string[] }) {
  if (options.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5">
      <h4 className="m-0 font-sans text-caption font-semibold text-secondary">{WORDS.choices}</h4>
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

interface Asking {
  include: Choice | null;
  leave: Choice | null;
  choice: Choice | null;
  leftOut: boolean;
}

function askingOf(finding: Finding, shown: Finding): Asking {
  const [include = null, leave = null] = finding.allowed;
  const choice = shownChoice(shown);
  return { include, leave, choice, leftOut: choice !== null && choice !== include };
}

function LeftOut({ finding, asking }: { finding: Finding; asking: Asking }) {
  if (!asking.leftOut) return null;
  const kept = asking.choice === "keep" && finding.code_before ? choiceLabel(finding, asking.choice) : undefined;
  return <LeftOutWord label={kept} />;
}

export function QuestionCard({ finding, decision, texts }: { finding: Finding; decision: DecisionProps; texts: NoteText[] }) {
  const { editable, currentKey, prompt, savingKey, onChoose, onPicked } = decision;
  const pending = prompt?.pending?.finding.key === finding.key ? prompt.pending : null;
  const asking = askingOf(finding, pending ? { ...finding, choice: pending.choice, decide_again: false } : finding);
  const { include, leave, choice, leftOut } = asking;
  const busy = savingKey === finding.key;
  const included = choice !== null && !leftOut;
  const quote = finding.evidence.at(0);
  const pick = (next: Choice) => () => {
    onChoose(finding, next);
    onPicked(finding, next);
  };
  const next = included ? leave : include;
  const canChoose = editable && include !== null && leave !== null;
  return (
    <FixLine
      rowKey={finding.key}
      title={finding.title}
      why={quote ? quoted(quote) : textValue(finding.reasoning)}
      kind={kindOf(finding)}
      marks={<Marks finding={finding} texts={texts} />}
      muted={leftOut}
      current={editable && currentKey === finding.key}
      check={{ included, busy, onToggle: canChoose && next ? pick(next) : null }}
      actions={canChoose && choice === null ? <LeaveOut text={finding.title} busy={busy} onLeave={pick(leave)} /> : <LeftOut finding={finding} asking={asking} />}
      footer={
        <>
          {pending && prompt ? (
            <DecisionOverride subject={finding.title} onConfirm={prompt.confirm} onCancel={prompt.cancel} />
          ) : (
            <OverrideStatus finding={finding} editable={editable && Boolean(prompt)} onAdd={() => prompt?.addReason(finding)} />
          )}
          <FindingThread findingKey={finding.key} title={finding.title} />
        </>
      }
    >
      {finding.reasoning ? <p className="m-0 text-body text-label-soft">{finding.reasoning}</p> : null}
      <QuoteList quotes={finding.evidence} tone={markTone(finding)} />
      <Choices options={stringList(finding.detail.options)} />
    </FixLine>
  );
}
