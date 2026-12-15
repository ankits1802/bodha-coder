import type { FixListing } from "@/lib/api/types";

export interface FixRun<T> {
  lead: string | null;
  items: [T, ...T[]];
}

export function fixRuns<T>(items: readonly T[], listingOf: (item: T) => FixListing | null | undefined): FixRun<T>[] {
  const runs: FixRun<T>[] = [];
  for (const item of items) {
    const lead = listingOf(item)?.lead ?? null;
    const last = runs.at(-1);
    if (lead !== null && last?.lead === lead) last.items.push(item);
    else runs.push({ lead, items: [item] });
  }
  return runs;
}

export function listedWords(item: { listing?: FixListing | null }, words: string): string {
  return item.listing?.label ?? words;
}
