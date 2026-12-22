"use client";

import { useEffect, useState } from "react";
import { openFolder } from "@/components/shared/visit-folders/visitFolders";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import type { FolderKind, QueueBatch, QueueFolderQuery, QueueFolders, QueuePage, QueueQuery } from "@/lib/api/types";
import { getQueue, getQueueBatches, getQueueFolders } from "@/lib/api/work";
import { BATCH_PARAM, FOLDER_PARAM, FOLDERS_PARAM } from "@/lib/paths";
import { openBatch, type OpenBatch } from "./queueBatches";
import { batchSection, folderSection, type QueueSection } from "./queueSections";
import { useSession } from "@/lib/session/useSession";
import { useHeldSections } from "./useHeldSections";
import type { QueueFilters } from "./useQueueFilters";

export interface QueueSections {
  state: RemoteStatus<QueueSection[]>;
  list: QueueSection[];
  batches: QueueBatch[];
  openId: string | null;
  missing: boolean;
  folded: boolean;
  rows: RemoteStatus<QueuePage>;
  page: QueuePage | null;
  counts: QueuePage | null;
  stale: boolean;
  toggle: (sectionId: string) => void;
  reloadRows: () => void;
  reload: () => void;
}

const NOTHING_OPEN: OpenBatch = { id: null, missing: false };

function folderQuery(filters: QueueFilters, kind: FolderKind): QueueFolderQuery {
  return { ...filters.listQuery, batch: filters.batchId || undefined, by: kind === "week" ? kind : undefined };
}

function sectionsOf(filters: QueueFilters, batches: RemoteStatus<QueueBatch[]>, folders: RemoteStatus<QueueFolders>): RemoteStatus<QueueSection[]> {
  const grouping = filters.grouping;
  if (grouping === "upload") return batches.status === "success" ? { status: "success", data: batches.data.map(batchSection) } : batches;
  return folders.status === "success" ? { status: "success", data: folders.data.folders.map((folder) => folderSection(folder, grouping)) } : folders;
}

function sourceOf(filters: QueueFilters, batches: RemoteStatus<QueueBatch[]>, folders: RemoteStatus<QueueFolders>): unknown {
  const settled = filters.grouping === "upload" ? batches : folders;
  return settled.status === "success" ? settled.data : null;
}

function batchMissing(filters: QueueFilters, batches: RemoteStatus<QueueBatch[]>): boolean {
  return filters.batchId !== "" && batches.status === "success" && !batches.data.some((batch) => batch.id === filters.batchId);
}

function openSection(filters: QueueFilters, list: QueueSection[], batches: RemoteStatus<QueueBatch[]>): OpenBatch {
  if (filters.grouping === "upload") return openBatch(filters.batchId, list.flatMap((section) => (section.batch ? [section.batch] : [])));
  return { id: openFolder(filters.folderId, list), missing: batchMissing(filters, batches) };
}

function lastPageOffset(total: number, pageSize: number): number {
  return total > 0 ? Math.floor((total - 1) / pageSize) * pageSize : 0;
}

function rowsQuery(filters: QueueFilters, open: OpenBatch): QueueQuery {
  if (filters.grouping !== "upload") return { ...filters.query, folder: open.id ?? undefined };
  return open.missing ? filters.query : { ...filters.query, batch: open.id ?? undefined };
}

export function useQueueSections(filters: QueueFilters): QueueSections {
  const tag = filters.searchTag;
  const { user } = useSession();
  const batches = useRemote(`queue-batches:${JSON.stringify(filters.listQuery)}${tag}`, () => getQueueBatches(filters.listQuery, filters.search));
  const kind = filters.grouping === "upload" ? null : filters.grouping;
  const asked = kind ? folderQuery(filters, kind) : null;
  const folders = useRemote(asked ? `queue-folders:${JSON.stringify(asked)}${tag}` : null, () => getQueueFolders(asked ?? {}, filters.search));
  const [foldedId, setFoldedId] = useState<string | null>(null);
  const state = sectionsOf(filters, batches.state, folders.state);
  const list = state.status === "success" ? state.data : [];
  const open = state.status === "success" ? openSection(filters, list, batches.state) : NOTHING_OPEN;
  const query = rowsQuery(filters, open);
  const rows = useRemote(state.status === "success" ? `queue:${JSON.stringify(query)}${tag}` : null, () => getQueue(query, filters.search));
  const view = useHeldSections({ state, source: sourceOf(filters, batches.state, folders.state), openId: open.id, rows: rows.state }, user?.practice?.id ?? "");
  const shown = rows.state.status === "success" ? rows.state.data : null;
  const stepBack = shown && shown.items.length === 0 ? lastPageOffset(shown.total, shown.page_size) : filters.offset;
  const { offset, update } = filters;

  useEffect(() => {
    if (stepBack < offset) update({ offset: stepBack ? String(stepBack) : null });
  }, [stepBack, offset, update]);

  function toggle(sectionId: string): void {
    if (sectionId === open.id) {
      setFoldedId(foldedId === sectionId ? null : sectionId);
      return;
    }
    setFoldedId(null);
    filters.update(kind ? { [FOLDERS_PARAM]: kind, [FOLDER_PARAM]: sectionId, offset: null } : { [BATCH_PARAM]: sectionId, offset: null });
  }

  return {
    state: view.state,
    list,
    batches: batches.state.status === "success" ? batches.state.data : [],
    openId: view.openId,
    missing: open.missing,
    folded: view.openId !== null && foldedId === view.openId,
    rows: view.rows,
    page: shown,
    counts: view.counts,
    stale: view.stale,
    toggle,
    reloadRows: rows.reload,
    reload: () => {
      batches.reload();
      folders.reload();
      rows.reload();
    },
  };
}
