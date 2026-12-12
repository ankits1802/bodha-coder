import type { QueryParams } from "@/hooks/useQueryParams";
import type { FixGroup, FixItem } from "@/lib/api/types";

export const LEAVE_PARAM = "leave";
const SEPARATOR = ",";
export const FIX_GROUPS: readonly FixGroup[] = ["finding", "specificity", "necessity", "missing"];
const MEAT_PREFIX = "meat:";

export interface FixChoices {
  leftOut: ReadonlySet<string>;
  toggle: (key: string) => void;
}

export function leftOutKeys(value: string | null): Set<string> {
  return new Set((value ?? "").split(SEPARATOR).filter(Boolean).map(decodeURIComponent));
}

export function leaveParam(keys: ReadonlySet<string>): string | null {
  return keys.size > 0 ? [...keys].sort().map(encodeURIComponent).join(SEPARATOR) : null;
}

export function toggledKey(keys: ReadonlySet<string>, key: string): Set<string> {
  const next = new Set(keys);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  return next;
}

export function fixChoices(query: QueryParams): FixChoices {
  const leftOut = leftOutKeys(query.get(LEAVE_PARAM));
  return { leftOut, toggle: (key) => query.update({ [LEAVE_PARAM]: leaveParam(toggledKey(leftOut, key)) }) };
}

export function openFixes(fixes: FixItem[]): FixItem[] {
  return fixes.filter((item) => !item.asked);
}

export function includedFixes(fixes: FixItem[], leftOut: ReadonlySet<string>): FixItem[] {
  return openFixes(fixes).filter((item) => !leftOut.has(item.key));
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
