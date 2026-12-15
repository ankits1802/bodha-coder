"use client";

import { useState } from "react";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import type { QueueBatch, QueuePage } from "@/lib/api/types";
import { getQueue, getQueueBatches } from "@/lib/api/work";
import { openBatch, type OpenBatch } from "./queueBatches";
import type { QueueFilters } from "./useQueueFilters";

export interface QueueBatches {
  state: RemoteStatus<QueueBatch[]>;
  list: QueueBatch[];
  openId: string | null;
  missing: boolean;
  folded: boolean;
  rows: RemoteStatus<QueuePage>;
  page: QueuePage | null;
  toggle: (batchId: string) => void;
  reloadRows: () => void;
  reload: () => void;
}

const NOTHING_OPEN: OpenBatch = { id: null, missing: false };

export function useQueueBatches(filters: QueueFilters): QueueBatches {
  const batches = useRemote(`queue-batches:${JSON.stringify(filters.listQuery)}`, () => getQueueBatches(filters.listQuery));
  const [foldedId, setFoldedId] = useState<string | null>(null);
  const list = batches.state.status === "success" ? batches.state.data : [];
  const open = batches.state.status === "success" ? openBatch(filters.batchId, list) : NOTHING_OPEN;
  const openId = open.id;
  const query = open.missing ? filters.query : { ...filters.query, batch: openId ?? undefined };
  const rows = useRemote(batches.state.status === "success" ? `queue:${JSON.stringify(query)}` : null, () => getQueue(query));

  function toggle(batchId: string): void {
    if (batchId === openId) {
      setFoldedId(foldedId === batchId ? null : batchId);
      return;
    }
    setFoldedId(null);
    filters.update({ batch: batchId, offset: null });
  }

  return {
    state: batches.state,
    list,
    openId,
    missing: open.missing,
    folded: openId !== null && foldedId === openId,
    rows: rows.state,
    page: rows.state.status === "success" ? rows.state.data : null,
    toggle,
    reloadRows: rows.reload,
    reload: () => {
      batches.reload();
      rows.reload();
    },
  };
}
