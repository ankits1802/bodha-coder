import { Button } from "@/components/ui/Button";
import { TextButton } from "@/components/ui/TextButton";
import { UPLOAD_TEXT } from "../strings";
import { entryStatus, hasPlacement, includedEntries, type UploadEntry } from "../uploadEntries";

interface UploadBarProps {
  entries: UploadEntry[];
  count: number;
  canStart: boolean;
  pending: boolean;
  error: string | null;
  onStart: () => void;
}

function blockers(entries: UploadEntry[]): { placement: UploadEntry[]; fix: UploadEntry[] } {
  const included = includedEntries(entries);
  return {
    placement: included.filter((entry) => !hasPlacement(entry)),
    fix: included.filter((entry) => entryStatus(entry) === "fix"),
  };
}

function showRow(entry: UploadEntry): void {
  const row = document.querySelector<HTMLElement>(`[data-entry="${CSS.escape(entry.id)}"]`);
  row?.scrollIntoView({ block: "center" });
  row?.querySelector<HTMLElement>("button, input")?.focus({ preventScroll: true });
}

export function UploadBar({ entries, count, canStart, pending, error, onStart }: UploadBarProps) {
  const words = UPLOAD_TEXT.bar;
  const blocked = blockers(entries);
  const first = blocked.placement[0] ?? blocked.fix[0] ?? null;
  return (
    <div className="sticky bottom-5 flex flex-wrap items-center justify-between gap-4 rounded-float bg-surface/95 py-3 pr-3 pl-5 shadow-float">
      <span className="flex flex-col gap-0.5">
        <span className="font-semibold">{words.ready(count)}</span>
        {blocked.placement.length > 0 ? <span className="text-footnote text-warn-text">{words.needsPlacement(blocked.placement.length)}</span> : null}
        {blocked.fix.length > 0 ? <span className="text-footnote text-bad-text">{words.needsFix(blocked.fix.length)}</span> : null}
        {error ? (
          <span role="alert" className="text-footnote text-bad-text">
            {error}
          </span>
        ) : null}
      </span>
      <span className="flex items-center gap-3">
        {first ? (
          <TextButton className="text-subhead" onClick={() => showRow(first)}>
            {words.show}
          </TextButton>
        ) : null}
        <Button variant="primary" size="lg" onClick={onStart} disabled={!canStart} pending={pending}>
          {words.start(count)}
        </Button>
      </span>
    </div>
  );
}
