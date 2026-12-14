import type { VoidableBatch } from "@/components/shared/batch-void/VoidBatchDialog";
import { batchCounts } from "@/components/shared/batchProgress";
import type { QueueBatch, QueueRow } from "@/lib/api/types";
import { formatInstantDay } from "@/lib/format";
import { EARLIER_BATCH } from "@/lib/paths";
import { QUEUE_TEXT } from "./strings";

export const BATCH_NAME_LIMIT = 80;
const SHOWN_WITH_VISIT = 1;
const SHOWN_WITHOUT_VISIT = 2;

export interface SuggestedChips {
  visit: string | null;
  others: string[];
  hidden: number;
}

export function openBatchId(chosen: string, batches: readonly QueueBatch[]): string | null {
  if (batches.some((batch) => batch.id === chosen)) return chosen;
  return (batches.find((batch) => batch.ready > 0) ?? batches[0])?.id ?? null;
}

export function noteTotal(batches: readonly QueueBatch[]): number {
  return batches.reduce((sum, batch) => sum + batch.total, 0);
}

export function isUploadRun(batch: QueueBatch): boolean {
  return batch.id !== EARLIER_BATCH;
}

export function liveNotes(batch: QueueBatch): number {
  return batchCounts(batch).total;
}

export function voidableBatch(batch: QueueBatch): VoidableBatch {
  const words = QUEUE_TEXT.batches;
  const day = batch.uploaded_at ? formatInstantDay(batch.uploaded_at) : "";
  return { id: batch.id, title: words.voidTitle(batch.name), facts: words.voidFacts(liveNotes(batch), day, batch.uploaded_by_name), counts: batch.counts };
}

export function suggestedChips(row: Pick<QueueRow, "visit_code" | "suggested">): SuggestedChips {
  const others = row.suggested.filter((code) => code !== row.visit_code);
  const room = row.visit_code ? SHOWN_WITH_VISIT : SHOWN_WITHOUT_VISIT;
  return { visit: row.visit_code, others: others.slice(0, room), hidden: Math.max(0, others.length - room) };
}
