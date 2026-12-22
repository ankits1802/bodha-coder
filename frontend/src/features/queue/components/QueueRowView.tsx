import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import Link from "next/link";
import type { MouseEvent } from "react";
import { CodeList } from "@/components/shared/CodeList";
import { CheckTarget } from "@/components/ui/CheckTarget";
import { StatusDot } from "@/components/ui/StatusDot";
import { LEVEL_GROUP_LABELS } from "@/lib/labels";
import { Td, Tr } from "@/components/ui/Table";
import type { QueueRow } from "@/lib/api/types";
import { formatDueIn, formatMoneyChange } from "@/lib/format";
import { NOTE_ROW_ATTRIBUTE, canOpen, isSelectable, patientName, type Member } from "../queueRules";
import { QUEUE_TEXT } from "../strings";
import { AssigneeChip } from "./AssigneeChip";
import { StatusCell } from "./StatusCell";
import { SuggestedCodes } from "./SuggestedCodes";

export interface RowControls {
  reviewHref: (noteId: string) => string;
  member: Member;
  selectable: boolean;
  canRemind: boolean;
  remindingId: string | null;
  canRetry: boolean;
  retryingId: string | null;
  onToggle: (noteId: string, extend?: boolean) => void;
  onRemind: (noteId: string) => void;
  onRetry: (noteId: string) => void;
  onOpen: (noteId: string) => void;
}

function SelectCell({ row, selected, controls }: { row: QueueRow; selected: boolean; controls: RowControls }) {
  const name = patientName(row);
  if (isSelectable(row, controls.member)) {
    return <CheckTarget label={QUEUE_TEXT.selectRow(name)} checked={selected} onChange={(extend) => controls.onToggle(row.id, extend)} />;
  }
  if (row.status === "queued" || row.status === "reading") {
    return <CheckTarget label={QUEUE_TEXT.stillReading(name)} disabled />;
  }
  return null;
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

function opensRow(event: MouseEvent<HTMLTableRowElement>): boolean {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return false;
  if (event.target instanceof Element && event.target.closest("a, button, input, label")) return false;
  return window.getSelection()?.isCollapsed ?? true;
}

export function QueueRowView({ row, selected, controls }: { row: QueueRow; selected: boolean; controls: RowControls }) {
  const due = formatDueIn(row.due_at);
  const openable = canOpen(row);
  return (
    <Tr
      selected={selected}
      className={openable ? "cursor-pointer focus-within:bg-row-selected" : ""}
      onClick={openable ? (event) => (opensRow(event) ? controls.onOpen(row.id) : undefined) : undefined}
      {...{ [NOTE_ROW_ATTRIBUTE]: row.id }}
    >
      {controls.selectable ? (
        <Td part="select" className="w-4">
          <SelectCell row={row} selected={selected} controls={controls} />
        </Td>
      ) : null}
      <Td part="title">
        {openable ? (
          <Link href={controls.reviewHref(row.id)} className="font-medium hover:underline">
            {patientName(row)}
          </Link>
        ) : (
          <span className="text-secondary">{patientName(row)}</span>
        )}
      </Td>
      <Td className="text-secondary">{row.provider_name}</Td>
      <Td label={QUEUE_TEXT.columns.billed}>
        <CodeList codes={row.billed} max={3} />
      </Td>
      <Td label={QUEUE_TEXT.columns.suggested}>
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
