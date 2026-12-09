import type { StatusTone } from "@/components/ui/StatusDot";
import type { DayFlag, ProviderDay } from "@/lib/api/types";
import { formatCount, formatMinutes, formatPercent } from "@/lib/format";
import { DAY_TEXT } from "./strings";

export const FLAG_TONES: Record<DayFlag, StatusTone> = {
  time_over_day: "warn",
  cloned_text: "bad",
  high_level_share: "warn",
  admission_same_day: "bad",
  visit_same_day: "warn",
};

export function clonedWith(day: ProviderDay, noteId: string): Set<string> {
  const partners = new Set<string>();
  for (const pair of day.duplicates) {
    if (pair.first === noteId) partners.add(pair.second);
    if (pair.second === noteId) partners.add(pair.first);
  }
  return partners;
}

export function dayFacts(day: ProviderDay): string[] {
  const facts = [DAY_TEXT.notes(formatCount(day.notes.length), day.notes.length)];
  if (day.timed_notes > 0) facts.push(DAY_TEXT.documented(formatMinutes(day.total_minutes)));
  for (const family of day.level_families) {
    const benchmark = family.benchmark === null ? null : formatPercent(family.benchmark);
    facts.push(DAY_TEXT.topLevels(family.label, formatPercent(family.share), benchmark));
  }
  if (day.repeat_visits.length > 0) facts.push(DAY_TEXT.repeats(formatCount(day.repeat_visits.length), day.repeat_visits.length));
  if (day.duplicates.length > 0) facts.push(DAY_TEXT.clonePairs(formatCount(day.duplicates.length), day.duplicates.length));
  return facts;
}

export function isQuietDay(day: ProviderDay): boolean {
  return day.notes.length <= 1 && day.flags.length === 0;
}

export function daySummary(day: ProviderDay): string {
  return day.flags.length === 0 ? DAY_TEXT.clear : day.flags.map((flag) => DAY_TEXT.flags[flag]).join(", ");
}

export function noteHref(noteId: string): string {
  return `/notes/${encodeURIComponent(noteId)}`;
}
