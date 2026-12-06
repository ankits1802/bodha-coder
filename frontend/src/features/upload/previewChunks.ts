import { ApiError } from "@/lib/api/errors";
import type { FilePreview } from "@/lib/api/types";
import { chunked, PREVIEW_CHUNK } from "./uploadChunks";
import { pause, withRetries, type Wait } from "./uploadRetry";

export const PREVIEWS_AT_ONCE = 2;

const REFUSED_FILE = 422;

export type ReadPageOne = (files: File[]) => Promise<FilePreview[]>;
export type OnPageOne = (files: File[], previews: FilePreview[] | null) => void;

function refusedFile(error: unknown): boolean {
  return error instanceof ApiError && error.status === REFUSED_FILE;
}

async function previewChunk(files: File[], read: ReadPageOne, onRead: OnPageOne, wait: Wait): Promise<void> {
  let previews: FilePreview[] | null = null;
  let split = false;
  try {
    previews = await withRetries(() => read(files), wait);
  } catch (error) {
    split = files.length > 1 && refusedFile(error);
  }
  if (!split) {
    onRead(files, previews);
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
