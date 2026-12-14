import { DriveRequestError, downloadItem, listFolder } from "@/lib/googleDrive/driveFiles";
import { FOLDER_TYPE, pickFromDrive, requestDriveToken, type DriveItem, type PickerSettings } from "@/lib/googleDrive/googlePicker";
import type { GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { DOCX_SUFFIX, DOCX_TYPE, PDF_SUFFIX, PDF_TYPE, isNoteType } from "@/lib/noteFiles";
import { UPLOAD_TEXT } from "./strings";

const GOOGLE_FILE_PREFIX = "application/vnd.google-apps.";
const DOWNLOADS_AT_ONCE = 4;

export type SkipReason = "googleFile" | "notNote" | "folder";
export type FailReason = "refused" | "missing" | "failed";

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
  closedFolders: string[];
}

type DriveProgress = (done: number, total: number) => void;

interface Located {
  item: DriveItem;
  folder: string;
}

interface Sorted {
  notes: DriveItem[];
  folders: DriveItem[];
  skipped: DriveSkip[];
}

interface Gathered {
  notes: Located[];
  skipped: DriveSkip[];
  closedFolders: string[];
}

function sortItems(items: DriveItem[]): Sorted {
  const sorted: Sorted = { notes: [], folders: [], skipped: [] };
  for (const item of items) {
    if (item.mimeType === FOLDER_TYPE) sorted.folders.push(item);
    else if (item.mimeType.startsWith(GOOGLE_FILE_PREFIX)) sorted.skipped.push({ name: item.name, reason: "googleFile" });
    else if (isNoteType(item.name, item.mimeType)) sorted.notes.push(item);
    else sorted.skipped.push({ name: item.name, reason: "notNote" });
  }
  return sorted;
}

function isPdf(item: DriveItem): boolean {
  return item.mimeType === PDF_TYPE || item.name.toLowerCase().endsWith(PDF_SUFFIX);
}

function noteFileName(item: DriveItem): string {
  const lowered = item.name.toLowerCase();
  if (lowered.endsWith(PDF_SUFFIX) || lowered.endsWith(DOCX_SUFFIX)) return item.name;
  return `${item.name}${isPdf(item) ? PDF_SUFFIX : DOCX_SUFFIX}`;
}

function driveFolderName(folder: string | null): string {
  return folder === null ? UPLOAD_TEXT.drive.picked : UPLOAD_TEXT.drive.folder(folder.replaceAll("/", "-"));
}

function driveFile(item: DriveItem, content: BlobPart, folder: string): File {
  const file = new File([content], noteFileName(item), { type: isPdf(item) ? PDF_TYPE : DOCX_TYPE });
  Object.defineProperty(file, "webkitRelativePath", { value: `${folder}/${file.name}` });
  return file;
}

function failReason(error: unknown): FailReason {
  if (!(error instanceof DriveRequestError)) return "failed";
  if (error.status === 401 || error.status === 403) return "refused";
  return error.status === 404 ? "missing" : "failed";
}

async function folderChildren(token: string, folder: DriveItem): Promise<DriveItem[]> {
  try {
    return await listFolder(token, folder.id);
  } catch (error) {
    if (error instanceof DriveRequestError) return [];
    throw error;
  }
}

async function gatherNotes(token: string, picked: DriveItem[]): Promise<Gathered> {
  const top = sortItems(picked);
  const gathered: Gathered = { notes: top.notes.map((item) => ({ item, folder: driveFolderName(null) })), skipped: [...top.skipped], closedFolders: [] };
  for (const folder of top.folders) {
    const children = await folderChildren(token, folder);
    if (children.length === 0) gathered.closedFolders.push(folder.name);
    const inside = sortItems(children);
    gathered.notes.push(...inside.notes.map((item) => ({ item, folder: driveFolderName(folder.name) })));
    gathered.skipped.push(...inside.skipped, ...inside.folders.map((child) => ({ name: child.name, reason: "folder" as const })));
  }
  return gathered;
}

async function downloadAll(token: string, notes: Located[], onProgress: DriveProgress): Promise<Pick<DriveImport, "files" | "failed">> {
  const outcomes: (File | DriveFailure)[] = new Array(notes.length);
  const queue = notes.map((note, index) => ({ ...note, index }));
  let done = 0;
  onProgress(done, notes.length);
  const lane = async () => {
    for (let next = queue.shift(); next; next = queue.shift()) {
      try {
        outcomes[next.index] = driveFile(next.item, await downloadItem(token, next.item), next.folder);
      } catch (error) {
        outcomes[next.index] = { name: next.item.name, reason: failReason(error) };
      }
      done += 1;
      onProgress(done, notes.length);
    }
  };
  await Promise.all(Array.from({ length: DOWNLOADS_AT_ONCE }, lane));
  return {
    files: outcomes.filter((outcome): outcome is File => outcome instanceof File),
    failed: outcomes.filter((outcome): outcome is DriveFailure => !(outcome instanceof File)),
  };
}

export async function importFromDrive(google: GoogleNamespace, settings: PickerSettings, onProgress: DriveProgress): Promise<DriveImport | null> {
  const token = await requestDriveToken(google, settings.client_id);
  if (!token) return null;
  const picked = await pickFromDrive(google, settings, token);
  if (!picked || picked.length === 0) return null;
  const gathered = await gatherNotes(token, picked);
  const downloaded = await downloadAll(token, gathered.notes, onProgress);
  return { ...downloaded, skipped: gathered.skipped, closedFolders: gathered.closedFolders };
}
