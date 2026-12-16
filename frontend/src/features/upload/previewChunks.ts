import { messageOf } from "@/lib/api/errors";
import type { FilePreview } from "@/lib/api/types";
import { chunked, PREVIEW_CHUNK } from "./uploadChunks";
import { isRefusal, namedRefusal } from "./uploadRefusal";
import { pause, UPLOAD_RETRIES, withRetries, type Wait } from "./uploadRetry";

export const PREVIEWS_AT_ONCE = 2;

export type PageOneOutcome = { kind: "read"; previews: FilePreview[] } | { kind: "refused"; reason: string } | { kind: "unread" };
export type ReadPageOne = (files: File[], signal?: AbortSignal) => Promise<FilePreview[]>;
export type OnPageOne = (files: File[], outcome: PageOneOutcome) => void;

export interface PreviewOptions {
  wait?: Wait;
  signal?: AbortSignal;
  keeps?: (file: File) => boolean;
}

interface Reading {
  read: ReadPageOne;
  onRead: OnPageOne;
  wait: Wait;
  signal: AbortSignal | undefined;
}

async function readOnce(files: File[], reading: Reading): Promise<PageOneOutcome> {
  const { read, wait, signal } = reading;
  try {
    return { kind: "read", previews: await withRetries(() => read(files, signal), wait, UPLOAD_RETRIES, signal) };
  } catch (error) {
    return isRefusal(error) ? { kind: "refused", reason: messageOf(namedRefusal(error, files)) } : { kind: "unread" };
  }
}

async function previewChunk(files: File[], reading: Reading): Promise<void> {
  const outcome = await readOnce(files, reading);
  if (reading.signal?.aborted) return;
  if (outcome.kind !== "refused" || files.length === 1) {
    reading.onRead(files, outcome);
    return;
  }
  const half = Math.ceil(files.length / 2);
  await previewChunk(files.slice(0, half), reading);
  await previewChunk(files.slice(half), reading);
}

export async function previewInChunks(files: File[], read: ReadPageOne, onRead: OnPageOne, options: PreviewOptions = {}): Promise<void> {
  const { wait = pause, signal, keeps = () => true } = options;
  const reading: Reading = { read, onRead, wait, signal };
  const queue = chunked(files, (file) => file.size, PREVIEW_CHUNK);
  const lane = async () => {
    for (let chunk = queue.shift(); chunk && !signal?.aborted; chunk = queue.shift()) {
      const kept = chunk.filter(keeps);
      if (kept.length > 0) await previewChunk(kept, reading);
    }
  };
  await Promise.all(Array.from({ length: PREVIEWS_AT_ONCE }, lane));
}
