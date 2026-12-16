import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import Link from "next/link";
import { CodeList } from "@/components/shared/CodeList";
import { noteStatus } from "@/components/shared/noteStatus";
import { StatusDot } from "@/components/ui/StatusDot";
import { LEVEL_GROUP_LABELS } from "@/lib/labels";
import { TextButton } from "@/components/ui/TextButton";
import { Td, Tr } from "@/components/ui/Table";
import type { Lane, LaneReason, QueueRow } from "@/lib/api/types";
import { formatDueIn, formatMoneyChange } from "@/lib/format";
import { NOTE_ROW_ATTRIBUTE, canOpen, isAwaitingProvider, isSelectable, noteHref, patientName, type Member } from "../queueRules";
import { QUEUE_TEXT } from "../strings";
import type { QueueGrouping } from "../useQueueFilters";
import { AssigneeChip } from "./AssigneeChip";
import { SuggestedCodes } from "./SuggestedCodes";

export interface RowControls {
  lane: Lane | undefined;
  reason: LaneReason | undefined;
  project: string;
  grouping: QueueGrouping;
  member: Member;
  selectable: boolean;
  canRemind: boolean;
  remindingId: string | null;
  canRetry: boolean;
  retryingId: string | null;
  onToggle: (noteId: string) => void;
  onRemind: (noteId: string) => void;
  onRetry: (noteId: string) => void;
}

function SelectCell({ row, selected, controls }: { row: QueueRow; selected: boolean; controls: RowControls }) {
  const name = patientName(row);
  if (isSelectable(row, controls.member)) {
    return (
      <input
        type="checkbox"
        className="size-4 accent-label"
        checked={selected}
        aria-label={QUEUE_TEXT.selectRow(name)}
        onChange={() => controls.onToggle(row.id)}
      />
    );
  }
  if (row.status === "queued" || row.status === "reading") {
    return <input type="checkbox" className="size-4 accent-label" disabled aria-label={QUEUE_TEXT.stillReading(name)} />;
  }
  return null;
}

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

function StatusCell({ row, controls }: { row: QueueRow; controls: RowControls }) {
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

function ImpactLine({ cents }: { cents: number | null }) {
  if (cents === null) return null;
  return (
    <span className="mt-0.5 block text-footnote text-secondary tabular-nums">
      <span className="sr-only">{QUEUE_TEXT.impact} </span>
      {formatMoneyChange(cents / 100)}
    </span>
  );
}

export function QueueRowView({ row, selected, controls }: { row: QueueRow; selected: boolean; controls: RowControls }) {
  const due = formatDueIn(row.due_at);
  return (
    <Tr selected={selected} {...{ [NOTE_ROW_ATTRIBUTE]: row.id }}>
      {controls.selectable ? (
        <Td className="w-4">
          <SelectCell row={row} selected={selected} controls={controls} />
        </Td>
      ) : null}
      <Td>
        {canOpen(row) ? (
          <Link href={noteHref(row.id, controls.lane, controls.reason, controls.project, controls.grouping)} className="font-medium hover:underline">
            {patientName(row)}
          </Link>
        ) : (
          <span className="text-secondary">{patientName(row)}</span>
        )}
      </Td>
      <Td className="text-secondary">{row.provider_name}</Td>
      <Td>
        <CodeList codes={row.billed} max={3} />
      </Td>
      <Td>
        <SuggestedCodes row={row} />
        <ImpactLine cents={row.impact_cents} />
      </Td>
      <Td>
        <span className="flex flex-col items-start gap-1">
          <StatusCell row={row} controls={controls} />
          {row.level_group ? (
            <StatusDot tone={LEVEL_GROUP_TONES[row.level_group]} className="text-footnote">
              {LEVEL_GROUP_LABELS[row.level_group]}
            </StatusDot>
          ) : null}
        </span>
      </Td>
      <Td className="w-12">
        <AssigneeChip name={row.assignee_name} />
      </Td>
      <Td className={`text-right whitespace-nowrap tabular-nums ${due.overdue ? "text-bad-text" : "text-secondary"}`}>
        {due.text}
      </Td>
    </Tr>
  );
}
