import { messageOf } from "@/lib/api/errors";
import type { FilePreview } from "@/lib/api/types";
import { chunked, PREVIEW_CHUNK } from "./uploadChunks";
import { isRefusal, namedRefusal } from "./uploadRefusal";
import { pause, withRetries, type Wait } from "./uploadRetry";

export const PREVIEWS_AT_ONCE = 2;

export type PageOneOutcome = { kind: "read"; previews: FilePreview[] } | { kind: "refused"; reason: string } | { kind: "unread" };
export type ReadPageOne = (files: File[]) => Promise<FilePreview[]>;
export type OnPageOne = (files: File[], outcome: PageOneOutcome) => void;

async function readOnce(files: File[], read: ReadPageOne, wait: Wait): Promise<PageOneOutcome> {
  try {
    return { kind: "read", previews: await withRetries(() => read(files), wait) };
  } catch (error) {
    return isRefusal(error) ? { kind: "refused", reason: messageOf(namedRefusal(error, files)) } : { kind: "unread" };
  }
}

async function previewChunk(files: File[], read: ReadPageOne, onRead: OnPageOne, wait: Wait): Promise<void> {
  const outcome = await readOnce(files, read, wait);
  if (outcome.kind !== "refused" || files.length === 1) {
    onRead(files, outcome);
    return;
  }
  const half = Math.ceil(files.length / 2);
  await previewChunk(files.slice(0, half), read, onRead, wait);
  await previewChunk(files.slice(half), read, onRead, wait);
}

export async function previewInChunks(files: File[], read: ReadPageOne, onRead: OnPageOne, wait: Wait = pause): Promise<void> {
  const queue = chunked(files, (file) => file.size, PREVIEW_CHUNK);
  const lane = async () => {
    for (let chunk = queue.shift(); chunk; chunk = queue.shift()) await previewChunk(chunk, read, onRead, wait);
  };
  await Promise.all(Array.from({ length: PREVIEWS_AT_ONCE }, lane));
}
