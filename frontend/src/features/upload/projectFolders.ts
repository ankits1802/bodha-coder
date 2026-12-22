import type { StatusTone } from "@/components/ui/StatusDot";
import { parseCodeList } from "@/lib/validation";
import { billedText, entryStatus, isReady, type UploadEntry } from "./uploadEntries";

export const LOOSE_FILES = "";
const MONTH_FOLDER = /^\d{4}[-/](0[1-9]|1[0-2])$/;

export interface FolderSummary {
  name: string;
  notes: number;
  reading: number;
  check: number;
  refused: number;
  uploaded: number;
  several: number;
  sameVisit: number;
  noCodeSet: number;
  outside: number;
}

type LeftOutKind = "refused" | "uploaded" | "several" | "sameVisit" | "noCodeSet" | "outside";
type RowKind = "reading" | "check" | LeftOutKind | "ready";

export type FolderState = { kind: "reading" } | { kind: "check" | LeftOutKind; count: number } | { kind: "ready" };

const LISTED_LEFT_OUT: readonly RowKind[] = ["several", "refused", "uploaded", "sameVisit", "noCodeSet"];

export function folderOf(file: File): string {
  const path = (file as { webkitRelativePath?: string }).webkitRelativePath ?? "";
  const folders = path.split("/").filter(Boolean).slice(0, -1);
  if (folders.length === 0) return LOOSE_FILES;
  return (folders.length === 1 ? folders : folders.slice(1)).join("/");
}

export function inCodes(entry: UploadEntry, codes: readonly string[] | null): boolean {
  if (codes === null || entry.pageOne === "reading") return true;
  const parsed = parseCodeList(billedText(entry));
  if (parsed.codes.length === 0) return true;
  return parsed.invalid.length > 0 || parsed.codes.some((code) => codes.includes(code));
}

function unstated(entry: UploadEntry, codes: readonly string[] | null): boolean {
  return codes !== null && entryStatus(entry) === "noCodes";
}

export function sendable(entries: UploadEntry[], codes: readonly string[] | null): UploadEntry[] {
  return entries.filter((entry) => inCodes(entry, codes));
}

function rowKind(entry: UploadEntry, codes: readonly string[] | null): RowKind {
  const status = entryStatus(entry);
  if (entry.pageOne === "reading") return "reading";
  if (status === "refused") return "refused";
  if (status === "several") return "several";
  if (!inCodes(entry, codes)) return "outside";
  if (status === "uploaded" || status === "duplicate") return "uploaded";
  if (status === "sameVisit" || status === "noCodeSet") return status;
  return isReady(entry) ? "ready" : "check";
}

export function toCheck(entries: UploadEntry[], codes: readonly string[] | null): UploadEntry[] {
  const rows = entries.map((entry) => ({ entry, kind: rowKind(entry, codes) }));
  const checked = rows.filter((row) => row.kind === "check");
  const withoutCodes = rows.filter((row) => row.kind === "ready" && unstated(row.entry, codes));
  const leftOut = rows.filter((row) => LISTED_LEFT_OUT.includes(row.kind));
  return [...checked, ...withoutCodes, ...leftOut].map((row) => row.entry);
}

function emptySummary(name: string): FolderSummary {
  return { name, notes: 0, reading: 0, check: 0, refused: 0, uploaded: 0, several: 0, sameVisit: 0, noCodeSet: 0, outside: 0 };
}

function counted(summary: FolderSummary, entry: UploadEntry, codes: readonly string[] | null): FolderSummary {
  const kind = rowKind(entry, codes);
  const next = { ...summary, notes: summary.notes + 1 };
  if (kind !== "ready") next[kind] += 1;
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
  if (summary.several > 0) return { kind: "several", count: summary.several };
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
  several: "warn",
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
      several: total.several + summary.several,
      sameVisit: total.sameVisit + summary.sameVisit,
      noCodeSet: total.noCodeSet + summary.noCodeSet,
      outside: total.outside + summary.outside,
    }),
    { refused: 0, uploaded: 0, several: 0, sameVisit: 0, noCodeSet: 0, outside: 0 },
  );
}
