import type { FixSection } from "@/lib/api/types";

export const FIX_ORDER: readonly FixSection[] = ["missing", "necessity", "specificity", "finding", "notes", "questions"];

export function fixRank(section: FixSection): number {
  return FIX_ORDER.indexOf(section);
}

export function inFixOrder<T>(items: readonly T[], sectionOf: (item: T) => FixSection): T[] {
  return [...items].sort((a, b) => fixRank(sectionOf(a)) - fixRank(sectionOf(b)));
}
