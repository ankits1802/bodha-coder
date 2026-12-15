import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import type { NoteHeader, ReturnView } from "@/lib/api/types";
import { RETURN_REASON_LABELS } from "@/lib/labels";
import { REVIEW_TEXT } from "../strings";
import { VoidedLine } from "./VoidedLine";

interface StatusBannerProps {
  note: NoteHeader;
  reason: string | null;
  onRetry: (() => void) | null;
  retryPending: boolean;
  canRestore: boolean;
  onRestored: () => void;
  levelUnread?: boolean;
}

const SETTLED: readonly NoteHeader["status"][] = ["approved", "exported", "audited"];

function returnedText(returned: ReturnView): string {
  const label = RETURN_REASON_LABELS[returned.reason];
  return REVIEW_TEXT.returned(returned.note ? `${label} · ${returned.note}` : label, returned.by);
}

export function StatusBanner({ note, reason, onRetry, retryPending, canRestore, onRestored, levelUnread = false }: StatusBannerProps) {
  const words = REVIEW_TEXT.banner;
  if (note.voided) return <VoidedLine noteId={note.id} voided={note.voided} canRestore={canRestore} onRestored={onRestored} />;
  if (note.status === "queued" || note.status === "reading") return <InlineAlert tone="warn">{words.reading}</InlineAlert>;
  if (SETTLED.includes(note.status)) return null;
  const action = onRetry ? (
    <Button size="sm" onClick={onRetry} pending={retryPending}>
      {words.retry}
    </Button>
  ) : null;
  if (note.status === "failed") {
    return (
      <InlineAlert tone="bad" action={action}>
        {reason ? words.failedBecause(reason) : words.failed}
      </InlineAlert>
    );
  }
  if (note.flag_reason) return <InlineAlert tone="warn">{REVIEW_TEXT.flagged(note.flag_reason)}</InlineAlert>;
  if (note.returned) return <InlineAlert tone="warn">{returnedText(note.returned)}</InlineAlert>;
  if (levelUnread) {
    return (
      <InlineAlert tone="warn" action={action}>
        {words.levelUnread}
      </InlineAlert>
    );
  }
  return null;
}
