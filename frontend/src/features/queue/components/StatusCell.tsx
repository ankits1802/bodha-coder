import { noteStatus } from "@/components/shared/noteStatus";
import { StatusDot } from "@/components/ui/StatusDot";
import { TextButton } from "@/components/ui/TextButton";
import type { QueueRow } from "@/lib/api/types";
import { isAwaitingProvider, patientName } from "../queueRules";
import { QUEUE_TEXT } from "../strings";
import type { RowControls } from "./QueueRowView";

interface RowActionProps {
  label: string;
  busy: boolean;
  onClick: () => void;
  children: string;
}

function RowAction({ label, busy, onClick, children }: RowActionProps) {
  return (
    <TextButton className="text-subhead" aria-label={label} disabled={busy} aria-busy={busy || undefined} onClick={onClick}>
      {children}
    </TextButton>
  );
}

export function StatusCell({ row, controls }: { row: QueueRow; controls: RowControls }) {
  const name = patientName(row);
  if (row.status === "failed") {
    return (
      <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <StatusDot size="cell" tone="bad">
          {QUEUE_TEXT.couldNotRead(row.failure)}
        </StatusDot>
        {controls.canRetry ? (
          <RowAction label={QUEUE_TEXT.readOneAgainLabel(name)} busy={controls.retryingId === row.id} onClick={() => controls.onRetry(row.id)}>
            {QUEUE_TEXT.readOneAgain}
          </RowAction>
        ) : null}
      </span>
    );
  }
  const status = noteStatus(row);
  return (
    <span className="flex items-center gap-2.5">
      <StatusDot size="cell" tone={status.tone}>{status.label}</StatusDot>
      {controls.canRemind && isAwaitingProvider(row) ? (
        <RowAction label={QUEUE_TEXT.remindLabel(name)} busy={controls.remindingId === row.id} onClick={() => controls.onRemind(row.id)}>
          {QUEUE_TEXT.remind}
        </RowAction>
      ) : null}
    </span>
  );
}
