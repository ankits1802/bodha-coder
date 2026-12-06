import type { UploadResult } from "@/lib/api/types";
import { uploadChunks } from "./uploadChunks";
import { includedEntries, makeUploadForm, type UploadEntry } from "./uploadEntries";
import { pause, withRetries, type Wait } from "./uploadRetry";

export interface ChunkSender {
  upload: (form: FormData) => Promise<UploadResult>;
  onSent: (chunk: UploadEntry[], result: UploadResult) => void;
  continuing: readonly string[];
  wait?: Wait;
}

export function mergedResult(earlier: UploadResult | null, next: UploadResult): UploadResult {
  if (!earlier) return next;
  const batchIds = [...new Set([...earlier.batch_ids, ...next.batch_ids])];
  return {
    batch_id: batchIds[0] ?? null,
    batch_ids: batchIds,
    accepted: [...earlier.accepted, ...next.accepted],
    duplicates: [...earlier.duplicates, ...next.duplicates],
  };
}

export function sendingTotal(entries: UploadEntry[]): number {
  return includedEntries(entries).length;
}

export async function sendInChunks(visitType: string, entries: UploadEntry[], sender: ChunkSender): Promise<void> {
  let continuing = sender.continuing;
  for (const chunk of uploadChunks(includedEntries(entries))) {
    const form = makeUploadForm(visitType, chunk, continuing);
    const result = await withRetries(() => sender.upload(form), sender.wait ?? pause);
    continuing = result.batch_ids;
    sender.onSent(chunk, result);
  }
}
