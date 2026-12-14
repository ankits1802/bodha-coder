import { CheckMark } from "@/components/ui/CheckMark";
import { CrossMark } from "@/components/ui/CrossMark";
import type { CheckLine, CheckState } from "../auditView";
import { REVIEW_TEXT } from "../strings";

export type MarkState = CheckState | "none";

const MARK_TONES: Record<MarkState, string> = {
  pass: "text-ok-text",
  fail: "text-bad-text",
  warn: "text-warn-text",
  none: "text-tertiary",
};

const NOTE_TONES: Record<CheckState, string> = {
  pass: "text-warn-text",
  fail: "text-bad-text",
  warn: "text-warn-text",
};

export function StateMark({ state }: { state: MarkState }) {
  return (
    <span aria-hidden="true" className={`flex h-6 w-4.5 flex-none items-center justify-center ${MARK_TONES[state]}`}>
      {state === "pass" ? <CheckMark size={15} /> : null}
      {state === "fail" ? <CrossMark size={13} /> : null}
      {state === "warn" || state === "none" ? <span className="h-0.5 w-2.5 bg-current" /> : null}
    </span>
  );
}

export function CheckList({ lines, label }: { lines: CheckLine[]; label: string }) {
  return (
    <ul aria-label={label} className="m-0 list-none p-0">
      {lines.map((line) => (
        <li key={line.key} className="flex items-start gap-3 border-t border-hairline px-1 py-3 first:border-t-0">
          <StateMark state={line.state} />
          <span className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
            <span className="text-body-lg">
              {line.label}
              <span className="sr-only">{`, ${REVIEW_TEXT.readiness.states[line.state]}`}</span>
            </span>
            {line.note ? <span className={`text-subhead ${NOTE_TONES[line.state]}`}>{line.note}</span> : null}
            {line.flag ? <span className="text-subhead font-semibold text-warn-text">{line.flag}</span> : null}
          </span>
        </li>
      ))}
    </ul>
  );
}
