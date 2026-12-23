import type { PlacedPart, SourceDetail } from "@/lib/api/types";
import { chunked } from "../uploadChunks";
import { entryStatus, isLeftOut, uploadDetail, type SplitPart, type UploadEntry } from "../uploadEntries";

export const PARTS_AT_ONCE = 20;
const PDF_TYPE = "application/pdf";

export interface PartGroup {
  sourceId: string;
  entries: UploadEntry[];
}

export interface PartFile {
  file: File;
  part: SplitPart;
}

export function openParts(source: SourceDetail): PartFile[] {
  return source.parts
    .filter((part) => part.outcome === null)
    .map((part) => ({
      file: new File([], part.name, { type: PDF_TYPE }),
      part: { id: part.id, sourceId: source.id, original: source.file_name, pages: part.pages },
    }));
}

function bySource(entries: readonly UploadEntry[]): PartGroup[] {
  const groups = new Map<string, UploadEntry[]>();
  for (const entry of entries) {
    if (!entry.part) continue;
    const group = groups.get(entry.part.sourceId);
    if (group) group.push(entry);
    else groups.set(entry.part.sourceId, [entry]);
  }
  return [...groups].flatMap(([sourceId, held]) =>
    chunked(held, () => 0, { files: PARTS_AT_ONCE, bytes: 0 }).map((chunk) => ({ sourceId, entries: chunk })),
  );
}

export function partGroups(entries: readonly UploadEntry[]): PartGroup[] {
  return bySource(entries);
}

export function placedParts(entries: readonly UploadEntry[]): PlacedPart[] {
  return entries.flatMap((entry) => (entry.part ? [{ part_id: entry.part.id, ...uploadDetail(entry) }] : []));
}

function leftOutReason(entry: UploadEntry, sent: ReadonlySet<UploadEntry>): PlacedPart["leave_out"] | null {
  const status = entryStatus(entry);
  if (status === "uploaded") return "already_uploaded";
  if (status === "sameVisit") return "same_visit";
  return isLeftOut(status) || sent.has(entry) ? null : "outside_codes";
}

interface LeftOut {
  sourceId: string;
  parts: PlacedPart[];
}

export function leftOutParts(entries: readonly UploadEntry[], sent: readonly UploadEntry[], removed: readonly UploadEntry[] = []): LeftOut[] {
  const included = new Set(sent);
  const reasons = new Map(entries.map((entry) => [entry, leftOutReason(entry, included)]));
  for (const entry of removed) reasons.set(entry, "removed");
  return bySource([...reasons.keys()].filter((entry) => reasons.get(entry))).map(({ sourceId, entries: held }) => ({
    sourceId,
    parts: held.flatMap((entry) => (entry.part ? [{ part_id: entry.part.id, upload_anyway: false, leave_out: reasons.get(entry) }] : [])),
  }));
}
