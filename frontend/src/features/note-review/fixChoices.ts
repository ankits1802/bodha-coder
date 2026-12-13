import type { FixGroup, FixItem, NoteDetail } from "@/lib/api/types";
import { MAX_WRITTEN } from "./askRequest";

export const FIX_GROUPS: readonly FixGroup[] = ["finding", "specificity", "necessity", "missing"];
const MEAT_PREFIX = "meat:";

export interface FixChoices {
  savingKey: string | null;
  error: string | null;
  toggle: (item: FixItem) => void;
}

export interface FixTally {
  total: number;
  included: number;
  toSend: number;
}

export function noteFixes(detail: Partial<Pick<NoteDetail, "fixes">>): FixItem[] {
  return detail.fixes ?? [];
}

export function isLeftOut(item: FixItem): boolean {
  return item.left_out === true && !item.asked;
}

export function openFixes(fixes: FixItem[]): FixItem[] {
  return fixes.filter((item) => !item.asked);
}

export function includedFixes(fixes: FixItem[]): FixItem[] {
  return openFixes(fixes).filter((item) => !isLeftOut(item));
}

export function prefilledFixes(fixes: FixItem[]): FixItem[] {
  return includedFixes(fixes).slice(0, MAX_WRITTEN);
}

export function askCount(questions: number, fixes: FixItem[]): number {
  return questions + prefilledFixes(fixes).length;
}

export function fixTally(fixes: FixItem[], questions: { total: number; included: number; toSend: number }): FixTally {
  return {
    total: questions.total + fixes.length,
    included: questions.included + fixes.filter((item) => !isLeftOut(item)).length,
    toSend: askCount(questions.toSend, fixes),
  };
}

export function fixesIn(fixes: FixItem[], group: FixGroup): FixItem[] {
  return fixes.filter((item) => item.group === group);
}

export type FixSource = FixGroup | "meat";

export function fixSource(item: Pick<FixItem, "key" | "group">): FixSource {
  return item.key.startsWith(MEAT_PREFIX) ? "meat" : item.group;
}

export function fixRowKey(item: Pick<FixItem, "key">): string {
  return `fix:${item.key}`;
}
