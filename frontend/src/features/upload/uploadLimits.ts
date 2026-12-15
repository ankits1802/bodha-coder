import { formatMegabytes, MEGABYTE } from "@/lib/format";
import { UPLOAD_TEXT } from "./strings";
import type { UploadEntry } from "./uploadEntries";

export interface RefusedFile {
  name: string;
  reason: string;
}

export function isOverLimit(bytes: number, maxFileMb: number): boolean {
  return bytes > maxFileMb * MEGABYTE;
}

export function sizeRefusal(file: File, maxFileMb: number): string | null {
  return isOverLimit(file.size, maxFileMb) ? UPLOAD_TEXT.files.overLimit(formatMegabytes(file.size), maxFileMb) : null;
}

export function refusedEntry(entry: UploadEntry, refusal: string): UploadEntry {
  return { ...entry, pageOne: "refused", refusal };
}

export function refusedForSize(entry: UploadEntry, maxFileMb: number): UploadEntry {
  const refusal = sizeRefusal(entry.file, maxFileMb);
  return refusal === null ? entry : refusedEntry(entry, refusal);
}

export function refusedFiles(entries: readonly UploadEntry[]): RefusedFile[] {
  return entries.filter((entry) => entry.pageOne === "refused").map((entry) => ({ name: entry.file.name, reason: entry.refusal ?? "" }));
}

export function refusalLine(file: RefusedFile): string {
  const named = file.reason.toLowerCase().startsWith(file.name.toLowerCase());
  return named ? file.reason : UPLOAD_TEXT.done.refused(file.name, file.reason);
}
