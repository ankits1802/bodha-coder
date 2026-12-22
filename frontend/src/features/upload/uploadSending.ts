import { messageOf } from "@/lib/api/errors";
import type { PlacedParts, UploadResult } from "@/lib/api/types";
import { partGroups, placedParts } from "./split/partEntries";
import { uploadChunks } from "./uploadChunks";
import { includedEntries, makeUploadForm, type UploadEntry } from "./uploadEntries";
import { isRefusal, namedRefusal } from "./uploadRefusal";
import { pause, withRetries, type Wait } from "./uploadRetry";

export interface ChunkSender {
  upload: (form: FormData) => Promise<UploadResult>;
  place: (sourceId: string, body: PlacedParts) => Promise<UploadResult>;
  onSent: (chunk: UploadEntry[], result: UploadResult) => void;
  onRefused: (entry: UploadEntry, reason: string) => void;
  run: string;
  projectId?: string | null;
  signal?: AbortSignal;
  wait?: Wait;
}

export interface SendRun {
  id: string;
  sent: number;
  day: string;
}

export function runOn(current: SendRun | null, day: string, newId: () => string): SendRun {
  return current?.day === day ? current : { id: newId(), sent: 0, day };
}

export const NOTHING_SENT: UploadResult = { batch_id: null, batch_ids: [], run_id: null, accepted: [], duplicates: [], same_visits: [], outside_codes: [] };

export function mergedResult(earlier: UploadResult | null, next: UploadResult): UploadResult {
  if (!earlier) return next;
  const batchIds = [...new Set([...earlier.batch_ids, ...next.batch_ids])];
  return {
    batch_id: batchIds[0] ?? null,
    batch_ids: batchIds,
    run_id: next.run_id ?? earlier.run_id,
    accepted: [...earlier.accepted, ...next.accepted],
    duplicates: [...earlier.duplicates, ...next.duplicates],
    same_visits: [...earlier.same_visits, ...next.same_visits],
    outside_codes: [...earlier.outside_codes, ...next.outside_codes],
  };
}

export function sendingTotal(entries: UploadEntry[]): number {
  return includedEntries(entries).length;
}

function sendingOf(visitType: string, chunk: UploadEntry[], sender: ChunkSender): () => Promise<UploadResult> {
  const sourceId = chunk[0]?.part?.sourceId;
  if (sourceId) return () => sender.place(sourceId, { parts: placedParts(chunk), visit_type: visitType, upload_run: sender.run });
  const form = makeUploadForm(visitType, chunk, sender.run, sender.projectId ?? null);
  return () => sender.upload(form);
}

async function sendChunk(visitType: string, chunk: UploadEntry[], sender: ChunkSender): Promise<void> {
  sender.signal?.throwIfAborted();
  try {
    sender.onSent(chunk, await withRetries(sendingOf(visitType, chunk, sender), sender.wait ?? pause));
  } catch (error) {
    if (!isRefusal(error)) throw error;
    await sendAround(visitType, chunk, sender, error);
  }
}

async function sendAround(visitType: string, chunk: UploadEntry[], sender: ChunkSender, refusal: unknown): Promise<void> {
  const [only] = chunk;
  if (only && chunk.length === 1) {
    sender.onRefused(only, messageOf(namedRefusal(refusal, [only.file])));
    return;
  }
  const half = Math.ceil(chunk.length / 2);
  await sendChunk(visitType, chunk.slice(0, half), sender);
  await sendChunk(visitType, chunk.slice(half), sender);
}

export async function sendInChunks(visitType: string, entries: UploadEntry[], sender: ChunkSender): Promise<void> {
  const included = includedEntries(entries);
  const chunks = [...uploadChunks(included.filter((entry) => !entry.part)), ...partGroups(included).map((group) => group.entries)];
  for (const chunk of chunks) await sendChunk(visitType, chunk, sender);
}
