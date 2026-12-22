import { Button } from "@/components/ui/Button";
import { TextButton } from "@/components/ui/TextButton";
import { UPLOAD_TEXT } from "../strings";
import { blockers, blockingField, includedEntries, isReady, readyEntries, type UploadEntry } from "../uploadEntries";
import { useFocusWhen } from "../useFocusWhen";
import { fieldId } from "./rowFields";

interface UploadBarProps {
  entries: UploadEntry[];
  count: number;
  canStart: boolean;
  pending?: boolean;
  error: string | null;
  onStart: () => void;
  onReveal?: (entry: UploadEntry) => void;
  startLabel?: string;
}

function showBlocker(entry: UploadEntry, reveal?: (entry: UploadEntry) => void): void {
  reveal?.(entry);
  const field = blockingField(entry);
  const target = field ? document.getElementById(fieldId(entry.id, field)) : null;
  target?.scrollIntoView({ block: "center", inline: "nearest" });
  target?.focus({ preventScroll: true });
}

export function UploadBar({ entries, count, canStart, pending = false, error, onStart, onReveal, startLabel }: UploadBarProps) {
  const words = UPLOAD_TEXT.bar;
  const message = useFocusWhen<HTMLSpanElement>(error);
  const blocked = blockers(entries);
  const first = includedEntries(entries).find((entry) => !isReady(entry)) ?? null;
  return (
    <div className="sticky bottom-[max(1.25rem,var(--spacing-home))] z-10 flex flex-wrap items-center justify-between gap-4 rounded-float bg-surface/95 py-3 pr-3 pl-5 shadow-float">
      <span className="flex flex-col gap-0.5">
        <span className="font-semibold">{words.ready(readyEntries(entries).length)}</span>
        {blocked.placement.length > 0 ? <span className="text-footnote text-warn-text">{words.needsPlacement(blocked.placement.length)}</span> : null}
        {blocked.check.length > 0 ? <span className="text-footnote text-warn-text">{words.needsCheck(blocked.check.length)}</span> : null}
        {blocked.fix.length > 0 ? <span className="text-footnote text-bad-text">{words.needsFix(blocked.fix.length)}</span> : null}
        {error ? (
          <span ref={message} role="alert" tabIndex={-1} className="text-footnote text-bad-text outline-none">
            {error}
          </span>
        ) : null}
      </span>
      <span className="flex items-center gap-3">
        {first ? (
          <TextButton className="text-subhead" onClick={() => showBlocker(first, onReveal)}>
            {words.show}
          </TextButton>
        ) : null}
        <Button variant="primary" size="lg" onClick={onStart} disabled={!canStart} pending={pending}>
          {startLabel ?? words.start(count)}
        </Button>
      </span>
    </div>
  );
}
