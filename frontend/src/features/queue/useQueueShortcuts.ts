"use client";

import { useRouter } from "next/navigation";
import { useShortcuts } from "@/components/shared/shortcuts/useShortcuts";
import type { QueueRow, User } from "@/lib/api/types";
import { NOTE_ROW_ATTRIBUTE, bulkAbilities, rowToToggle, selectsRows } from "./queueRules";
import type { QueueFilters } from "./useQueueFilters";
import type { HeldSelection } from "./useQueueSelection";

interface QueueShortcutInputs {
  user: User;
  filters: QueueFilters;
  rows: QueueRow[];
  selection: HeldSelection;
  nextHref: string | null;
  onAssign: () => void;
}

function focusedNoteId(): string | null {
  const active = document.activeElement;
  if (!(active instanceof HTMLElement)) return null;
  return active.closest(`[${NOTE_ROW_ATTRIBUTE}]`)?.getAttribute(NOTE_ROW_ATTRIBUTE) ?? null;
}

function stepRow(step: 1 | -1): void {
  const links = [...document.querySelectorAll<HTMLElement>(`[${NOTE_ROW_ATTRIBUTE}] a[href]`)];
  const at = links.findIndex((link) => link.closest(`[${NOTE_ROW_ATTRIBUTE}]`)?.getAttribute(NOTE_ROW_ATTRIBUTE) === focusedNoteId());
  const next = at === -1 ? (step === 1 ? 0 : links.length - 1) : Math.min(Math.max(at + step, 0), links.length - 1);
  links[next]?.focus();
}

export function useQueueShortcuts({ user, filters, rows, selection, nextHref, onAssign }: QueueShortcutInputs): void {
  const router = useRouter();
  const selectable = selectsRows(user);
  const selected = rows.filter((row) => selection.selectedIds.includes(row.id));
  const assignable = selected.length > 0 && bulkAbilities(selected, user).assign;

  function toggleRow(): void {
    const noteId = rowToToggle(rows, user, selection.selectedIds, focusedNoteId());
    if (noteId) selection.toggle(noteId);
  }

  useShortcuts("queue", {
    reviewNext: nextHref ? () => router.push(nextHref) : undefined,
    mine: () => filters.update({ assigned: filters.assigned === "me" ? null : "me", offset: null }),
    nextRow: () => stepRow(1),
    previousRow: () => stepRow(-1),
    selectRow: selectable ? toggleRow : undefined,
    assignSelected: selectable && assignable ? onAssign : undefined,
  });
}
