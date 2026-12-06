import type { CopiedPattern, CopiedTextProvider } from "@/lib/api/types";
import { formatCalendarDay, formatCount } from "@/lib/format";
import { COMPLIANCE_TEXT } from "./strings";

const words = COMPLIANCE_TEXT.copiedText;

export function patternFacts(pattern: CopiedPattern): string[] {
  return [
    words.notes(formatCount(pattern.notes), pattern.notes),
    words.patients(formatCount(pattern.patients), pattern.patients),
    words.span(formatCalendarDay(pattern.first_date), formatCalendarDay(pattern.last_date)),
  ];
}

export function providerFacts(row: CopiedTextProvider): string[] {
  return row.patterns.length > 0 ? [words.notes(formatCount(row.notes), row.notes)] : [];
}

export function patternCount(row: CopiedTextProvider): string {
  return words.patterns(formatCount(row.patterns.length), row.patterns.length);
}

export function outsideAiCount(row: CopiedTextProvider): string {
  return words.outsideAi(formatCount(row.outside_ai_notes.length), row.outside_ai_notes.length);
}
