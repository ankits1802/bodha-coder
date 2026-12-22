import { StatusDot } from "@/components/ui/StatusDot";
import { TextButton } from "@/components/ui/TextButton";
import { useSettled } from "@/hooks/useSettled";
import { UPLOAD_TEXT } from "../strings";
import { blockers, countByStatus, type UploadEntry } from "../uploadEntries";

const ANNOUNCE_AFTER_MS = 1000;

interface FileSummaryProps {
  entries: UploadEntry[];
  reading: number;
  onConfirmAll: () => void;
}

export function FileSummary({ entries, reading, onConfirmAll }: FileSummaryProps) {
  const words = UPLOAD_TEXT.files;
  const counts = countByStatus(entries);
  const confirmable = blockers(entries).check.length;
  const previewing = reading > 0;
  const announced = useSettled(previewing ? "" : words.announce(entries.length, counts.ready, counts.check, counts.fix), ANNOUNCE_AFTER_MS);
  return (
    <div className="flex flex-wrap items-center gap-4.5">
      <span className="text-body-lg font-semibold">{words.count(entries.length)}</span>
      {previewing ? <StatusDot tone="neutral">{words.reading(reading)}</StatusDot> : <StatusDot tone="ok">{words.ready(counts.ready)}</StatusDot>}
      {counts.check > 0 ? <StatusDot tone="warn">{words.check(counts.check)}</StatusDot> : null}
      {counts.fix > 0 ? <StatusDot tone="bad">{words.fix(counts.fix)}</StatusDot> : null}
      {counts.duplicate > 0 ? <StatusDot tone="warn">{words.duplicate(counts.duplicate)}</StatusDot> : null}
      {counts.uploaded > 0 ? <StatusDot tone="warn">{words.uploaded(counts.uploaded)}</StatusDot> : null}
      {counts.several > 0 ? <StatusDot tone="warn">{words.several(counts.several)}</StatusDot> : null}
      {counts.sameVisit > 0 ? <StatusDot tone="warn">{words.sameVisit(counts.sameVisit)}</StatusDot> : null}
      {counts.refused > 0 ? <StatusDot tone="bad">{words.refused(counts.refused)}</StatusDot> : null}
      {counts.noCodeSet > 0 ? <StatusDot tone="bad">{words.noCodeSet(counts.noCodeSet)}</StatusDot> : null}
      {counts.noCodes > 0 ? <StatusDot tone="neutral">{words.noCodes(counts.noCodes)}</StatusDot> : null}
      {confirmable > 1 && !previewing ? (
        <TextButton className="text-subhead" onClick={onConfirmAll}>
          {words.confirmAll(confirmable)}
        </TextButton>
      ) : null}
      <p aria-live="polite" className="sr-only">
        {announced}
      </p>
    </div>
  );
}
