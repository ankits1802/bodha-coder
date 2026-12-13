import { isIsoDate } from "@/lib/dates";
import { formatCalendarDay } from "@/lib/format";
import { UPLOAD_TEXT } from "./strings";
import type { CodeSetRange, UploadEntry } from "./uploadEntries";

export function codeSetGapOn(serviceDate: string, range: CodeSetRange): string | null {
  if (!isIsoDate(serviceDate)) return null;
  if (serviceDate < range.visitRulesFrom) return UPLOAD_TEXT.files.olderVisitRules(formatCalendarDay(range.visitRulesFrom, "year"));
  if (serviceDate < range.from) return UPLOAD_TEXT.files.noCodeSetBefore(formatCalendarDay(range.from, "year"));
  if (serviceDate > range.through) return UPLOAD_TEXT.files.noCodeSetAfter(formatCalendarDay(range.through, "year"));
  return null;
}

export function withCodeSetGap(entry: UploadEntry, range: CodeSetRange): UploadEntry {
  if (entry.codeSetGap?.serviceDate === entry.serviceDate) return entry;
  const reason = codeSetGapOn(entry.serviceDate, range);
  return reason === null ? entry : { ...entry, codeSetGap: { serviceDate: entry.serviceDate, reason } };
}
