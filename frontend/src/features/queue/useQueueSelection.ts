"use client";

import { useState } from "react";
import type { QueueRow } from "@/lib/api/types";
import { isSelectable, type Member } from "./queueRules";

export interface QueueSelection {
  selectedIds: string[];
  select: (noteIds: string[]) => void;
  toggle: (noteId: string, extend?: boolean) => void;
}

export interface HeldSelection extends Omit<QueueSelection, "toggle"> {
  toggle: (noteId: string) => void;
  extend: (noteId: string, order: readonly string[]) => void;
}

export function throughTo(order: readonly string[], anchor: string | null, noteId: string): string[] {
  const from = anchor === null ? -1 : order.indexOf(anchor);
  const to = order.indexOf(noteId);
  if (from === -1 || to === -1) return [noteId];
  return order.slice(Math.min(from, to), Math.max(from, to) + 1);
}

export function selectionOn(rows: QueueRow[], member: Member, selection: HeldSelection): QueueSelection {
  const order = rows.filter((row) => isSelectable(row, member)).map((row) => row.id);
  return { ...selection, toggle: (noteId, extend) => (extend ? selection.extend(noteId, order) : selection.toggle(noteId)) };
}

export function useQueueSelection(filterKey: string): HeldSelection {
  const [selection, setSelection] = useState<{ key: string; ids: string[]; anchor: string | null }>({ key: filterKey, ids: [], anchor: null });
  const selectedIds = selection.key === filterKey ? selection.ids : [];
  const select = (noteIds: string[]) => setSelection({ key: filterKey, ids: noteIds, anchor: null });
  const anchor = selection.key === filterKey ? selection.anchor : null;
  const toggle = (noteId: string) =>
    setSelection({ key: filterKey, ids: selectedIds.includes(noteId) ? selectedIds.filter((id) => id !== noteId) : [...selectedIds, noteId], anchor: noteId });
  const extend = (noteId: string, order: readonly string[]) =>
    setSelection({ key: filterKey, ids: [...new Set([...selectedIds, ...throughTo(order, anchor, noteId)])], anchor: noteId });
  return { selectedIds, select, toggle, extend };
}
