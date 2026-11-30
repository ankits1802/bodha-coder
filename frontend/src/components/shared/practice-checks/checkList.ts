import type { CheckKey, Checks, CheckTiers, ServiceTier } from "@/lib/api/types";

export const CHECK_ORDER: readonly CheckKey[] = ["em", "icd", "cdi", "audit", "mips", "hcc"];

export type LockedChecks = Partial<Record<CheckKey, ServiceTier>>;

export function withAllChecks(checks: Checks): Checks {
  return { ...checks, hcc: checks.hcc ?? false };
}

export function sameChecks(left: Checks, right: Checks): boolean {
  return CHECK_ORDER.every((key) => (left[key] ?? false) === (right[key] ?? false));
}

export function lockedChecks(entitled: Checks, tiers: CheckTiers): LockedChecks {
  return Object.fromEntries(CHECK_ORDER.filter((key) => !entitled[key]).map((key) => [key, tiers[key]]));
}
