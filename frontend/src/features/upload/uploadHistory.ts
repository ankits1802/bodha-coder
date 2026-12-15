import type { VoidableBatch } from "@/components/shared/batch-void/VoidBatchDialog";
import { batchCounts } from "@/components/shared/batchProgress";
import type { StatusTone } from "@/components/ui/StatusDot";
import type { UploadedBatch } from "@/lib/api/types";
import { formatCalendarDay, formatCount, formatInstantDay } from "@/lib/format";
import { queueBatchPath } from "@/lib/paths";
import { UPLOAD_TEXT } from "./strings";

export interface UploadStatus {
  tone: StatusTone;
  label: string;
}

export function uploadStatus(batch: Pick<UploadedBatch, "counts">): UploadStatus {
  const counts = batchCounts(batch);
  const words = UPLOAD_TEXT.history;
  if (counts.failed > 0) return { tone: "bad", label: words.failed(formatCount(counts.failed)) };
  if (counts.pending > 0) return { tone: "neutral", label: words.reading(formatCount(counts.pending)) };
  return { tone: "ok", label: words.read };
}

export function batchQueueHref(runId: string | null, projectId: string | null = null): string {
  return queueBatchPath(runId, { project: projectId });
}

export function voidableUpload(batch: UploadedBatch): VoidableBatch {
  const words = UPLOAD_TEXT.voidBatch;
  const facts = words.facts(batch.provider_name, batchCounts(batch).total, formatInstantDay(batch.created_at), batch.uploaded_by);
  return { target: { kind: "upload", id: batch.id }, title: words.title(formatCalendarDay(batch.service_date)), facts };
}
