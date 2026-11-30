import type { ServiceTier, ServiceTierInput, ServiceUsage, TierRates } from "@/lib/api/types";
import { formatCents } from "@/lib/format";
import { SERVICE_TIER_LABELS } from "@/lib/labels";

export const MAX_RATE_CENTS = 10_000;
const WHOLE_CENTS = /^\d+$/;

export interface TierDraft {
  tier: ServiceTier;
  rate: string;
}

export function tierDraft(usage: ServiceUsage): TierDraft {
  return { tier: usage.tier, rate: usage.custom_rate ? String(usage.rate_cents) : "" };
}

export function tierInput(draft: TierDraft): ServiceTierInput | null {
  const text = draft.rate.trim();
  if (text === "") return { tier: draft.tier, rate_cents: null };
  if (!WHOLE_CENTS.test(text)) return null;
  const cents = Number(text);
  return cents <= MAX_RATE_CENTS ? { tier: draft.tier, rate_cents: cents } : null;
}

export function tierLabels(rates: TierRates): Record<ServiceTier, string> {
  return {
    coding: `${SERVICE_TIER_LABELS.coding} · ${formatCents(rates.coding)}`,
    queries: `${SERVICE_TIER_LABELS.queries} · ${formatCents(rates.queries)}`,
    complete: `${SERVICE_TIER_LABELS.complete} · ${formatCents(rates.complete)}`,
  };
}
