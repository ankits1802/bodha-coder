import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { Td } from "@/components/ui/Table";
import { TextButton } from "@/components/ui/TextButton";
import { SPLIT_TEXT } from "../split/strings";
import { UPLOAD_TEXT } from "../strings";
import { entryStatus, needsConfirm, type EntryStatus, type UploadEntry } from "../uploadEntries";

const TONES: Record<EntryStatus, StatusTone> = {
  ready: "ok",
  check: "warn",
  fix: "bad",
  duplicate: "warn",
  uploaded: "warn",
  several: "warn",
  sameVisit: "warn",
  refused: "bad",
  noCodeSet: "bad",
  noCodes: "neutral",
};

interface FileStatusCellProps {
  entry: UploadEntry;
  splitPending: boolean;
  onKeep: (id: string) => void;
  onSplit: (id: string) => void;
  onUploadAnyway: (id: string) => void;
  onConfirm: (id: string) => void;
  onRemove: (id: string) => void;
}

export function FileStatusCell({ entry, splitPending, onKeep, onSplit, onUploadAnyway, onConfirm, onRemove }: FileStatusCellProps) {
  const words = UPLOAD_TEXT.row;
  const status = entryStatus(entry);
  const confirmable = (status === "check" || status === "fix") && needsConfirm(entry);
  return (
    <Td className="align-top">
      <span className="flex flex-col items-start gap-1.5">
        <StatusDot tone={TONES[status]}>{UPLOAD_TEXT.status[status]}</StatusDot>
        {status === "noCodeSet" ? <span className="text-footnote text-bad-text">{entry.codeSetGap?.reason}</span> : null}
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {status === "duplicate" ? (
            <TextButton className="text-subhead" data-row-action="" aria-label={words.keepLabel(entry.file.name)} onClick={() => onKeep(entry.id)}>
              {words.keep}
            </TextButton>
          ) : null}
          {status === "several" ? (
            <TextButton
              className="text-subhead"
              data-row-action=""
              aria-label={SPLIT_TEXT.row.splitLabel(entry.file.name)}
              disabled={splitPending}
              onClick={() => onSplit(entry.id)}
            >
              {SPLIT_TEXT.row.split}
            </TextButton>
          ) : null}
          {status === "sameVisit" ? (
            <TextButton className="text-subhead" data-row-action="" aria-label={words.uploadAnywayLabel(entry.file.name)} onClick={() => onUploadAnyway(entry.id)}>
              {words.uploadAnyway}
            </TextButton>
          ) : null}
          {confirmable ? (
            <TextButton className="text-subhead" data-row-action="" aria-label={words.confirmLabel(entry.file.name)} onClick={() => onConfirm(entry.id)}>
              {words.confirm}
            </TextButton>
          ) : null}
          <TextButton className="text-subhead" data-row-action="" data-row-remove="" aria-label={words.removeLabel(entry.file.name)} onClick={() => onRemove(entry.id)}>
            {UPLOAD_TEXT.table.remove}
          </TextButton>
        </span>
      </span>
    </Td>
  );
}
