import type { PlanCatalog, PlanStatus, PlanSubscription, PlanTerms, PlanTier, ServiceUsage } from "@/lib/api/types";

export const TRIAL_TERMS: PlanTerms = { key: "trial", pricing: "free", max_users: 5, max_providers: 2 };
export const PER_CHART_TERMS: PlanTerms = { key: "per_chart", pricing: "per_chart", max_users: null, max_providers: null };
export const ENTERPRISE_TERMS: PlanTerms = { key: "enterprise", pricing: "custom", max_users: null, max_providers: null };

export const CODING_TIER: PlanTier = { tier: "coding", rate_cents: 20, checks: ["audit", "em", "icd"], asks_providers: false };
export const COMPLETE_TIER: PlanTier = {
  tier: "complete",
  rate_cents: 50,
  checks: ["audit", "cdi", "em", "hcc", "icd", "mips"],
  asks_providers: true,
};

export const CATALOG: PlanCatalog = {
  plans: [TRIAL_TERMS, PER_CHART_TERMS, ENTERPRISE_TERMS],
  tiers: [COMPLETE_TIER],
  providers: ["stripe"],
  trial_days: 14,
};

export const COMPLETE_SERVICE: ServiceUsage = {
  tier: "complete",
  rate_cents: 50,
  default_rate_cents: 50,
  custom_rate: false,
  enterprise: false,
  month: "2026-11",
  charts: 0,
  amount_cents: 0,
};
export const ENTERPRISE_SERVICE: ServiceUsage = { ...COMPLETE_SERVICE, rate_cents: 30, custom_rate: true, enterprise: true };
export const CODING_SERVICE: ServiceUsage = { ...COMPLETE_SERVICE, tier: "coding", rate_cents: 20, default_rate_cents: 20 };

export function planStatus(changes: Partial<PlanStatus> = {}): PlanStatus {
  return {
    plan: "trial",
    standing: "trial",
    renews_on: "2026-12-02",
    trial_days_left: 3,
    ending_soon: true,
    users: 1,
    user_limit: 5,
    providers: 1,
    provider_limit: 2,
    subscription: null,
    service: COMPLETE_SERVICE,
    ...changes,
  };
}

export function subscription(changes: Partial<PlanSubscription> = {}): PlanSubscription {
  return {
    provider: "stripe",
    interval: "monthly",
    status: "active",
    cancel_at_period_end: false,
    current_period_end: "2027-01-15",
    managed_by: "portal",
    ...changes,
  };
}
