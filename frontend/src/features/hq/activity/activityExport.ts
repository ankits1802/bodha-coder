import { getHqActivity } from "@/lib/api/hq";
import type { HqActivityEntry, HqActivityQuery } from "@/lib/api/types";

export const EXPORT_PAGE = 5000;

export type ActivityFilter = Pick<HqActivityQuery, "practice_id" | "action" | "search">;

export async function everyEntry(filter: ActivityFilter): Promise<HqActivityEntry[]> {
  const entries: HqActivityEntry[] = [];
  let total = Number.POSITIVE_INFINITY;
  while (entries.length < total) {
    const page = await getHqActivity({ ...filter, offset: entries.length, limit: EXPORT_PAGE });
    if (page.items.length === 0) break;
    entries.push(...page.items);
    total = page.total;
  }
  return entries;
}
