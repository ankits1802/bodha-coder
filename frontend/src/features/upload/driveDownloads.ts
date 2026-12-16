import { DriveRequestError, downloadItem } from "@/lib/googleDrive/driveFiles";
import { isDriveDisconnected, type TokenSource } from "@/lib/googleDrive/driveTokens";
import { driveFile, type PlacedItem } from "./driveSorting";
import { pause, withRetries, type RetryPolicy } from "./uploadRetry";

const DOWNLOADS_AT_ONCE = 4;
const SERVER_ERROR = 500;
const UNREPORTED: ReadonlySet<FailReason> = new Set<FailReason>(["exportTooLarge", "disconnected"]);

export type FailReason = "refused" | "missing" | "busy" | "failed" | "exportTooLarge" | "disconnected";

export interface DriveFailure {
  name: string;
  reason: FailReason;
}

export type DriveProgress = (done: number, total: number) => void;

export interface Downloaded {
  files: File[];
  failed: DriveFailure[];
  errors: unknown[];
}

function isDriveTransient(error: unknown): boolean {
  return error instanceof DriveRequestError && (error.rateLimited || error.status >= SERVER_ERROR);
}

export const DRIVE_RETRIES: RetryPolicy = { delays: [1_000, 2_000, 4_000], isTransient: isDriveTransient };

function failReason(error: unknown): FailReason {
  if (isDriveDisconnected(error)) return "disconnected";
  if (!(error instanceof DriveRequestError)) return "failed";
  if (error.exportTooLarge) return "exportTooLarge";
  if (error.rateLimited) return "busy";
  if (error.status === 401 || error.status === 403) return "refused";
  return error.status === 404 ? "missing" : "failed";
}

export async function downloadAll(tokens: TokenSource, notes: PlacedItem[], onProgress: DriveProgress, signal?: AbortSignal): Promise<Downloaded> {
  const outcomes: (File | DriveFailure)[] = new Array(notes.length);
  const errors: unknown[] = [];
  const queue = notes.map((entry, index) => ({ entry, index }));
  let done = 0;
  onProgress(done, notes.length);
  const lane = async () => {
    for (let next = queue.shift(); next && !signal?.aborted; next = queue.shift()) {
      const { entry, index } = next;
      try {
        outcomes[index] = driveFile(entry, await withRetries(() => downloadItem(tokens, entry.item, signal), pause, DRIVE_RETRIES, signal));
      } catch (error) {
        if (signal?.aborted) return;
        const reason = failReason(error);
        if (!UNREPORTED.has(reason)) errors.push(error);
        outcomes[index] = { name: entry.item.name, reason };
      }
      done += 1;
      onProgress(done, notes.length);
    }
  };
  await Promise.all(Array.from({ length: DOWNLOADS_AT_ONCE }, lane));
  signal?.throwIfAborted();
  return {
    files: outcomes.filter((outcome): outcome is File => outcome instanceof File),
    failed: outcomes.filter((outcome): outcome is DriveFailure => !(outcome instanceof File)),
    errors,
  };
}
