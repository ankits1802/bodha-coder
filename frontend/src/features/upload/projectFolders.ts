import type { StatusTone } from "@/components/ui/StatusDot";
import { parseCodeList } from "@/lib/validation";
import { entryStatus, includedEntries, isLeftOut, isReady, type UploadEntry } from "./uploadEntries";

export const LOOSE_FILES = "";
const MONTH_FOLDER = /^\d{4}-(0[1-9]|1[0-2])$/;

export interface FolderSummary {
  name: string;
  notes: number;
  reading: number;
  check: number;
  refused: number;
  uploaded: number;
  sameVisit: number;
  noCodeSet: number;
  outside: number;
}

type LeftOutKind = "refused" | "uploaded" | "sameVisit" | "noCodeSet" | "outside";

export type FolderState = { kind: "reading" } | { kind: "check" | LeftOutKind; count: number } | { kind: "ready" };

export function folderOf(file: File): string {
  const path = (file as { webkitRelativePath?: string }).webkitRelativePath ?? "";
  const parts = path.split("/").filter(Boolean);
  return parts.length >= 2 ? (parts[parts.length - 2] ?? LOOSE_FILES) : LOOSE_FILES;
}

export function inCodes(entry: UploadEntry, codes: readonly string[] | null): boolean {
  if (codes === null || entry.pageOne === "reading") return true;
  const parsed = parseCodeList(entry.billed ?? "");
  return parsed.invalid.length > 0 || parsed.codes.some((code) => codes.includes(code));
}

export function sendable(entries: UploadEntry[], codes: readonly string[] | null): UploadEntry[] {
  return entries.filter((entry) => inCodes(entry, codes));
}

export function toCheck(entries: UploadEntry[]): UploadEntry[] {
  return includedEntries(entries).filter((entry) => !isReady(entry) && entry.pageOne !== "reading");
}

function emptySummary(name: string): FolderSummary {
  return { name, notes: 0, reading: 0, check: 0, refused: 0, uploaded: 0, sameVisit: 0, noCodeSet: 0, outside: 0 };
}

function counted(summary: FolderSummary, entry: UploadEntry, codes: readonly string[] | null): FolderSummary {
  const status = entryStatus(entry);
  const next = { ...summary, notes: summary.notes + 1 };
  if (entry.pageOne === "reading") return { ...next, reading: next.reading + 1 };
  if (status === "refused") return { ...next, refused: next.refused + 1 };
  if (!inCodes(entry, codes)) return { ...next, outside: next.outside + 1 };
  if (status === "uploaded" || status === "duplicate") return { ...next, uploaded: next.uploaded + 1 };
  if (status === "sameVisit") return { ...next, sameVisit: next.sameVisit + 1 };
  if (status === "noCodeSet") return { ...next, noCodeSet: next.noCodeSet + 1 };
  if (!isLeftOut(status) && !isReady(entry)) return { ...next, check: next.check + 1 };
  return next;
}

export function folderSummaries(entries: UploadEntry[], codes: readonly string[] | null): FolderSummary[] {
  const folders = new Map<string, FolderSummary>();
  for (const entry of entries) {
    const name = folderOf(entry.file);
    folders.set(name, counted(folders.get(name) ?? emptySummary(name), entry, codes));
  }
  return [...folders.values()].sort((first, second) => {
    if (first.name === LOOSE_FILES || second.name === LOOSE_FILES) return first.name === LOOSE_FILES ? 1 : -1;
    return first.name.localeCompare(second.name, undefined, { numeric: true });
  });
}

export function folderState(summary: FolderSummary): FolderState {
  if (summary.reading > 0) return { kind: "reading" };
  if (summary.check > 0) return { kind: "check", count: summary.check };
  if (summary.refused > 0) return { kind: "refused", count: summary.refused };
  if (summary.uploaded > 0) return { kind: "uploaded", count: summary.uploaded };
  if (summary.sameVisit > 0) return { kind: "sameVisit", count: summary.sameVisit };
  if (summary.noCodeSet > 0) return { kind: "noCodeSet", count: summary.noCodeSet };
  if (summary.outside > 0) return { kind: "outside", count: summary.outside };
  return { kind: "ready" };
}

export const FOLDER_TONES: Record<FolderState["kind"], StatusTone> = {
  reading: "neutral",
  check: "warn",
  refused: "bad",
  uploaded: "warn",
  sameVisit: "warn",
  noCodeSet: "bad",
  outside: "neutral",
  ready: "ok",
};

export function areMonths(summaries: readonly FolderSummary[]): boolean {
  return summaries.length > 0 && summaries.every((summary) => MONTH_FOLDER.test(summary.name));
}

export function leftOutTotals(summaries: readonly FolderSummary[]): Omit<FolderSummary, "name" | "notes" | "reading" | "check"> {
  return summaries.reduce(
    (total, summary) => ({
      refused: total.refused + summary.refused,
      uploaded: total.uploaded + summary.uploaded,
      sameVisit: total.sameVisit + summary.sameVisit,
      noCodeSet: total.noCodeSet + summary.noCodeSet,
      outside: total.outside + summary.outside,
    }),
    { refused: 0, uploaded: 0, sameVisit: 0, noCodeSet: 0, outside: 0 },
  );
}
