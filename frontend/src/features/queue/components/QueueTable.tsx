"use client";

import { GroupRow, Table, Th } from "@/components/ui/Table";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import type { QueueRow } from "@/lib/api/types";
import { useSession } from "@/lib/session/useSession";
import { groupLabel, groupRows } from "../groupRows";
import { isSelectable, type Member } from "../queueRules";
import { QUEUE_TEXT } from "../strings";
import { QueueRowView, type RowControls } from "./QueueRowView";

interface QueueTableProps {
  rows: QueueRow[];
  grouped: boolean;
  selectedIds: string[];
  controls: RowControls;
  onSelectAll: (noteIds: string[]) => void;
}

function SelectAll({ rows, selectedIds, member, onSelectAll }: Omit<QueueTableProps, "controls" | "grouped"> & { member: Member }) {
  const eligible = rows.filter((row) => isSelectable(row, member)).map((row) => row.id);
  const allSelected = eligible.length > 0 && eligible.every((id) => selectedIds.includes(id));
  return (
    <input
      type="checkbox"
      className="size-4 accent-label"
      aria-label={QUEUE_TEXT.selectAll}
      disabled={eligible.length === 0}
      checked={allSelected}
      onChange={() => onSelectAll(allSelected ? [] : eligible)}
    />
  );
}

export function QueueTable({ rows, grouped, selectedIds, controls, onSelectAll }: QueueTableProps) {
  const today = usePracticeToday();
  const { user } = useSession();
  const columns = controls.selectable ? 8 : 7;
  const words = QUEUE_TEXT.columns;
  return (
    <Table label={QUEUE_TEXT.tableLabel} minWidth="lg" stacked>
      <thead>
        <tr>
          {controls.selectable ? (
            <Th className="w-4">
              <SelectAll rows={rows} selectedIds={selectedIds} member={controls.member} onSelectAll={onSelectAll} />
            </Th>
          ) : null}
          <Th>{words.patient}</Th>
          <Th>{words.provider}</Th>
          <Th>{words.billed}</Th>
          <Th>{words.suggested}</Th>
          <Th>{words.status}</Th>
          <Th>{words.assigned}</Th>
          <Th className="text-right">{words.due}</Th>
        </tr>
      </thead>
      {grouped ? (
        groupRows(rows, user?.practice?.time_zone).map((group) => (
          <tbody key={group.key}>
            <GroupRow colSpan={columns}>{groupLabel(group, today)}</GroupRow>
            {group.rows.map((row) => (
              <QueueRowView key={row.id} row={row} selected={selectedIds.includes(row.id)} controls={controls} />
            ))}
          </tbody>
        ))
      ) : (
        <tbody>
          {rows.map((row) => (
            <QueueRowView key={row.id} row={row} selected={selectedIds.includes(row.id)} controls={controls} />
          ))}
        </tbody>
      )}
    </Table>
  );
}
