import type { UploadResult } from "@/lib/api/types";
import { uploadChunks } from "./uploadChunks";
import { includedEntries, makeUploadForm, type UploadEntry } from "./uploadEntries";
import { namedRefusal } from "./uploadRefusal";
import { pause, withRetries, type Wait } from "./uploadRetry";

export interface ChunkSender {
  upload: (form: FormData) => Promise<UploadResult>;
  onSent: (chunk: UploadEntry[], result: UploadResult) => void;
  run: string;
  projectId?: string | null;
  signal?: AbortSignal;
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
    same_visits: [...earlier.same_visits, ...next.same_visits],
    outside_codes: [...earlier.outside_codes, ...next.outside_codes],
  };
}

export function sendingTotal(entries: UploadEntry[]): number {
  return includedEntries(entries).length;
}

async function sendChunk(visitType: string, chunk: UploadEntry[], sender: ChunkSender): Promise<UploadResult> {
  const form = makeUploadForm(visitType, chunk, sender.run, sender.projectId ?? null);
  try {
    return await withRetries(() => sender.upload(form), sender.wait ?? pause);
  } catch (error) {
    throw namedRefusal(error, chunk.map((entry) => entry.file));
  }
}

export async function sendInChunks(visitType: string, entries: UploadEntry[], sender: ChunkSender): Promise<void> {
  for (const chunk of uploadChunks(includedEntries(entries))) {
    sender.signal?.throwIfAborted();
    sender.onSent(chunk, await sendChunk(visitType, chunk, sender));
  }
}
