import { CrossMark } from "@/components/ui/CrossMark";
import { REVIEW_TEXT } from "../strings";
import { DECISION_TOGGLE } from "../useFindingFocus";

const WORDS = REVIEW_TEXT.fix;

interface LeaveOutProps {
  text: string;
  leftOut: boolean;
  busy?: boolean;
  onToggle: () => void;
}

export function LeaveOut({ text, leftOut, busy = false, onToggle }: LeaveOutProps) {
  const look = leftOut ? "bg-fill text-label" : "bg-transparent text-secondary hover:bg-fill-plain-hover hover:text-label";
  return (
    <button
      type="button"
      aria-pressed={leftOut}
      aria-busy={busy || undefined}
      aria-label={WORDS.leaveOutLabel(text)}
      onClick={onToggle}
      {...{ [DECISION_TOGGLE]: "" }}
      className={`inline-flex h-8 flex-none cursor-pointer items-center gap-1.5 rounded-full border-0 px-3 text-subhead font-medium transition-colors ${look}`}
    >
      {leftOut ? <CrossMark size={10} className="flex-none" /> : null}
      {WORDS.leaveOut}
    </button>
  );
}

export function LeftOutWord() {
  return <span className="flex-none text-subhead text-secondary">{WORDS.leftOut}</span>;
}
