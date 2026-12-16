import type { FolderKind } from "@/lib/api/types";
import { addDays, dayInMonth, parseIsoDate, weekdayOf } from "@/lib/dates";
import { formatMonthYear, formatWeekRange } from "@/lib/format";

export const FOLDER_KINDS: readonly FolderKind[] = ["month", "week"];
const WEEK: FolderKind = "week";
const DAYS_IN_WEEK = 7;
const MONDAY = 1;
const LAST_DAY_OF_MONTH = 31;

export interface VisitFolderSpan {
  id: string;
  start: string;
  end: string;
}

export function folderKindFrom(value: string | null): FolderKind {
  return value === WEEK ? WEEK : "month";
}

export function folderKindParam(kind: FolderKind): string | null {
  return kind === WEEK ? WEEK : null;
}

export function folderName(folder: VisitFolderSpan, kind: FolderKind): string {
  if (kind === WEEK) return formatWeekRange(folder.start, folder.end);
  const start = parseIsoDate(folder.start);
  return start ? formatMonthYear(start.year, start.month) : folder.id;
}

export function openFolder(chosen: string, folders: readonly Pick<VisitFolderSpan, "id">[]): string | null {
  if (folders.some((folder) => folder.id === chosen)) return chosen;
  return folders[0]?.id ?? null;
}

function weekAround(serviceDate: string): VisitFolderSpan | null {
  const weekday = weekdayOf(serviceDate);
  const monday = weekday === null ? null : addDays(serviceDate, -((weekday - MONDAY + DAYS_IN_WEEK) % DAYS_IN_WEEK));
  const sunday = monday ? addDays(monday, DAYS_IN_WEEK - 1) : null;
  return monday && sunday ? { id: monday, start: monday, end: sunday } : null;
}

export function folderAround(serviceDate: string, kind: FolderKind): VisitFolderSpan | null {
  if (kind === WEEK) return weekAround(serviceDate);
  const day = parseIsoDate(serviceDate);
  if (!day) return null;
  const start = dayInMonth(day.year, day.month, 1);
  return { id: start.slice(0, "YYYY-MM".length), start, end: dayInMonth(day.year, day.month, LAST_DAY_OF_MONTH) };
}
