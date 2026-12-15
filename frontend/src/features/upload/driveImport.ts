import { DriveRequestError, downloadItem } from "@/lib/googleDrive/driveFiles";
import { GOOGLE_DOC_TYPE, openPicker, requestDriveToken, type DriveItem, type OpenPicker, type PickerSettings } from "@/lib/googleDrive/googlePicker";
import type { GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { DOCX_SUFFIX, DOCX_TYPE, PDF_SUFFIX, PDF_TYPE, isNoteType } from "@/lib/noteFiles";
import { reportDriveFailures } from "./driveReports";
import { UPLOAD_TEXT } from "./strings";
import { isOverLimit } from "./uploadLimits";
import { pause, withRetries, type RetryPolicy } from "./uploadRetry";

const GOOGLE_FILE_PREFIX = "application/vnd.google-apps.";
const DOWNLOADS_AT_ONCE = 4;
const SERVER_ERROR = 500;
const PATH_SEPARATORS = /[/\\]/g;
const SEPARATOR_STAND_IN = "-";

export type SkipReason = "googleFile" | "notNote" | "tooLarge";
export type FailReason = "refused" | "missing" | "busy" | "failed";

export interface DriveSkip {
  name: string;
  reason: SkipReason;
}

export interface DriveFailure {
  name: string;
  reason: FailReason;
}

export interface DriveImport {
  files: File[];
  skipped: DriveSkip[];
  failed: DriveFailure[];
}

type DriveProgress = (done: number, total: number) => void;

export interface DriveSteps {
  shown: (picker: OpenPicker) => void;
  progress: DriveProgress;
}

interface Sorted {
  notes: DriveItem[];
  skipped: DriveSkip[];
}

interface Downloaded {
  files: File[];
  failed: DriveFailure[];
  errors: unknown[];
}

function isDriveTransient(error: unknown): boolean {
  return error instanceof DriveRequestError && (error.rateLimited || error.status >= SERVER_ERROR);
}

export const DRIVE_RETRIES: RetryPolicy = { delays: [1_000, 2_000, 4_000], isTransient: isDriveTransient };

function skipReason(item: DriveItem, maxFileMb: number): SkipReason | null {
  if (item.mimeType === GOOGLE_DOC_TYPE) return null;
  if (item.mimeType.startsWith(GOOGLE_FILE_PREFIX)) return "googleFile";
  if (!isNoteType(item.name, item.mimeType)) return "notNote";
  return item.sizeBytes !== null && isOverLimit(item.sizeBytes, maxFileMb) ? "tooLarge" : null;
}

function sortItems(items: DriveItem[], maxFileMb: number): Sorted {
  const sorted: Sorted = { notes: [], skipped: [] };
  for (const item of items) {
    const reason = skipReason(item, maxFileMb);
    if (reason === null) sorted.notes.push(item);
    else sorted.skipped.push({ name: item.name, reason });
  }
  return sorted;
}

function isPdf(item: DriveItem): boolean {
  if (item.mimeType === GOOGLE_DOC_TYPE) return false;
  return item.mimeType === PDF_TYPE || item.name.toLowerCase().endsWith(PDF_SUFFIX);
}

function noteFileName(item: DriveItem): string {
  const name = item.name.replaceAll(PATH_SEPARATORS, SEPARATOR_STAND_IN);
  const suffix = isPdf(item) ? PDF_SUFFIX : DOCX_SUFFIX;
  return name.toLowerCase().endsWith(suffix) ? name : `${name}${suffix}`;
}

function driveFile(item: DriveItem, content: BlobPart): File {
  const name = noteFileName(item);
  const file = new File([content], name, { type: isPdf(item) ? PDF_TYPE : DOCX_TYPE });
  Object.defineProperty(file, "webkitRelativePath", { value: `${UPLOAD_TEXT.drive.picked}/${name}` });
  return file;
}

function failReason(error: unknown): FailReason {
  if (!(error instanceof DriveRequestError)) return "failed";
  if (error.rateLimited) return "busy";
  if (error.status === 401 || error.status === 403) return "refused";
  return error.status === 404 ? "missing" : "failed";
}

async function downloadAll(token: string, notes: DriveItem[], onProgress: DriveProgress): Promise<Downloaded> {
  const outcomes: (File | DriveFailure)[] = new Array(notes.length);
  const errors: unknown[] = [];
  const queue = notes.map((item, index) => ({ item, index }));
  let done = 0;
  onProgress(done, notes.length);
  const lane = async () => {
    for (let next = queue.shift(); next; next = queue.shift()) {
      const { item, index } = next;
      try {
        outcomes[index] = driveFile(item, await withRetries(() => downloadItem(token, item), pause, DRIVE_RETRIES));
      } catch (error) {
        errors.push(error);
        outcomes[index] = { name: item.name, reason: failReason(error) };
      }
      done += 1;
      onProgress(done, notes.length);
    }
  };
  await Promise.all(Array.from({ length: DOWNLOADS_AT_ONCE }, lane));
  return {
    files: outcomes.filter((outcome): outcome is File => outcome instanceof File),
    failed: outcomes.filter((outcome): outcome is DriveFailure => !(outcome instanceof File)),
    errors,
  };
}

export async function importFromDrive(google: GoogleNamespace, settings: PickerSettings, maxFileMb: number, steps: DriveSteps): Promise<DriveImport | null> {
  const token = await requestDriveToken(google, settings.client_id);
  if (!token) return null;
  const picker = openPicker(google, settings, token, UPLOAD_TEXT.drive.picker);
  steps.shown(picker);
  const picked = await picker.picked;
  if (!picked || picked.length === 0) return null;
  const sorted = sortItems(picked, maxFileMb);
  const { errors, ...downloaded } = await downloadAll(token, sorted.notes, steps.progress);
  reportDriveFailures(errors);
  return { ...downloaded, skipped: sorted.skipped };
}
