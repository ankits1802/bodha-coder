import { CrossMark } from "@/components/ui/CrossMark";
import { REVIEW_TEXT } from "../strings";
import { DECISION_TOGGLE } from "../useFindingFocus";

const WORDS = REVIEW_TEXT.fix;
const PILL = "inline-flex h-8 flex-none cursor-pointer items-center gap-1.5 rounded-full border-0 px-3 text-subhead font-medium transition-colors";
const QUIET = "bg-transparent text-secondary hover:bg-fill-plain-hover hover:text-label";

interface LeaveOutProps {
  text: string;
  leftOut: boolean;
  busy?: boolean;
  onToggle: () => void;
}

export function LeaveOut({ text, leftOut, busy = false, onToggle }: LeaveOutProps) {
  const look = leftOut ? "bg-fill text-label" : QUIET;
  return (
    <button
      type="button"
      aria-pressed={leftOut}
      aria-busy={busy || undefined}
      aria-label={WORDS.leaveOutLabel(text)}
      onClick={() => {
        if (!busy) onToggle();
      }}
      {...{ [DECISION_TOGGLE]: "" }}
      className={`${PILL} ${look}`}
    >
      {leftOut ? <CrossMark size={10} className="flex-none" /> : null}
      {WORDS.leaveOut}
    </button>
  );
}

interface UndecidedProps {
  text: string;
  busy: boolean;
  onInclude: () => void;
  onLeave: () => void;
}

export function IncludeOrLeave({ text, busy, onInclude, onLeave }: UndecidedProps) {
  const act = (choose: () => void) => () => {
    if (!busy) choose();
  };
  return (
    <span aria-busy={busy || undefined} className="flex flex-none items-center gap-1">
      <button type="button" aria-label={WORDS.includeLabel(text)} onClick={act(onInclude)} {...{ [DECISION_TOGGLE]: "" }} className={`${PILL} ${QUIET}`}>
        {WORDS.include}
      </button>
      <button type="button" aria-label={WORDS.leaveOutLabel(text)} onClick={act(onLeave)} className={`${PILL} ${QUIET}`}>
        {WORDS.leaveOut}
      </button>
    </span>
  );
}

export function LeftOutWord({ label = WORDS.leftOut }: { label?: string }) {
  return <span className="flex-none text-subhead text-secondary">{label}</span>;
}
