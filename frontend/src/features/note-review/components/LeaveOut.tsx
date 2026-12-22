import { REVIEW_TEXT } from "../strings";

const WORDS = REVIEW_TEXT.fix;

interface LeaveOutProps {
  text: string;
  busy: boolean;
  onLeave: () => void;
}

export function LeaveOut({ text, busy, onLeave }: LeaveOutProps) {
  return (
    <button
      type="button"
      aria-busy={busy || undefined}
      aria-label={WORDS.leaveOutLabel(text)}
      onClick={() => {
        if (!busy) onLeave();
      }}
      className="h-8 flex-none cursor-pointer rounded-control border-0 bg-transparent px-3 text-subhead font-medium text-secondary transition-colors hover:bg-fill-plain-hover hover:text-label pointer-coarse:min-h-11"
    >
      {WORDS.leaveOut}
    </button>
  );
}

export function LeftOutWord({ label = WORDS.leftOut }: { label?: string }) {
  return <span className="flex-none text-subhead text-secondary">{label}</span>;
}
