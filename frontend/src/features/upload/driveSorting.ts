import { GOOGLE_DOC_TYPE, type DriveItem } from "@/lib/googleDrive/driveItem";
import { DOCX_SUFFIX, DOCX_TYPE, PDF_SUFFIX, PDF_TYPE } from "@/lib/noteFiles";
import { UPLOAD_TEXT } from "./strings";
import { isOverLimit } from "./uploadLimits";

const TAKEN_TYPES: ReadonlySet<string> = new Set([PDF_TYPE, DOCX_TYPE, GOOGLE_DOC_TYPE]);
const SEPARATORS = ["/", "\\"] as const;
const SEPARATOR_STAND_IN = "-";
const PATH_JOIN = "/";

export type SkipReason = "notNote" | "tooLarge";

export interface DriveSkip {
  name: string;
  reason: SkipReason;
}

export interface PlacedItem {
  item: DriveItem;
  folders: string[];
}

export interface Sorted {
  notes: PlacedItem[];
  skipped: DriveSkip[];
}

function skipReason(item: DriveItem, maxFileMb: number): SkipReason | null {
  if (!TAKEN_TYPES.has(item.mimeType)) return "notNote";
  return item.sizeBytes !== null && isOverLimit(item.sizeBytes, maxFileMb) ? "tooLarge" : null;
}

export function sortPlaced(placed: PlacedItem[], maxFileMb: number): Sorted {
  const sorted: Sorted = { notes: [], skipped: [] };
  for (const entry of placed) {
    const reason = skipReason(entry.item, maxFileMb);
    if (reason === null) sorted.notes.push(entry);
    else sorted.skipped.push({ name: entry.item.name, reason });
  }
  return sorted;
}

export function safeName(name: string): string {
  return SEPARATORS.reduce((cleaned, separator) => cleaned.replaceAll(separator, SEPARATOR_STAND_IN), name);
}

function isPdf(item: DriveItem): boolean {
  return item.mimeType === PDF_TYPE;
}

function noteFileName(item: DriveItem): string {
  const name = safeName(item.name);
  const suffix = isPdf(item) ? PDF_SUFFIX : DOCX_SUFFIX;
  return name.toLowerCase().endsWith(suffix) ? name : `${name}${suffix}`;
}

export function driveFile(entry: PlacedItem, content: BlobPart): File {
  const name = noteFileName(entry.item);
  const file = new File([content], name, { type: isPdf(entry.item) ? PDF_TYPE : DOCX_TYPE });
  const folders = entry.folders.length > 0 ? entry.folders : [UPLOAD_TEXT.drive.picked];
  Object.defineProperty(file, "webkitRelativePath", { value: [...folders, name].join(PATH_JOIN) });
  return file;
}
