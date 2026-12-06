import type { ServiceTierInput, ServiceUsage, TierRates } from "@/lib/api/types";
import { formatCents } from "@/lib/format";
import { PLAN_LABELS, SERVICE_TIER_LABELS } from "@/lib/labels";

export const MAX_RATE_CENTS = 10_000;
const WHOLE_CENTS = /^\d+$/;

export type TierPlan = "complete" | "enterprise" | "coding";

export interface TierDraft {
  plan: TierPlan;
  rate: string;
}

const OFFERED: readonly TierPlan[] = ["complete", "enterprise"];
const KEPT: readonly TierPlan[] = [...OFFERED, "coding"];

export function tierPlans(usage: ServiceUsage): readonly TierPlan[] {
  return usage.tier === "coding" ? KEPT : OFFERED;
}

export function tierDraft(usage: ServiceUsage): TierDraft {
  const plan: TierPlan = usage.tier === "coding" ? "coding" : usage.enterprise ? "enterprise" : "complete";
  return { plan, rate: usage.custom_rate ? String(usage.rate_cents) : "" };
}

export function asksRate(plan: TierPlan): boolean {
  return plan !== "complete";
}

export function rateIsOptional(plan: TierPlan): boolean {
  return plan === "coding";
}

function cents(text: string): number | null {
  if (!WHOLE_CENTS.test(text)) return null;
  const value = Number(text);
  return value <= MAX_RATE_CENTS ? value : null;
}

export function tierInput(draft: TierDraft): ServiceTierInput | null {
  if (draft.plan === "complete") return { tier: "complete", rate_cents: null };
  const text = draft.rate.trim();
  const tier = draft.plan === "coding" ? "coding" : "complete";
  if (text === "") return rateIsOptional(draft.plan) ? { tier, rate_cents: null } : null;
  const rate = cents(text);
  return rate === null ? null : { tier, rate_cents: rate };
}

export function tierLabels(rates: TierRates): Record<TierPlan, string> {
  return {
    complete: `${SERVICE_TIER_LABELS.complete} · ${formatCents(rates.complete)}`,
    enterprise: PLAN_LABELS.enterprise,
    coding: `${SERVICE_TIER_LABELS.coding} · ${formatCents(rates.coding)}`,
  };
}
