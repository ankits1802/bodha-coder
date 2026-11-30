import { CHECK_TEXT } from "@/components/shared/practice-checks/strings";
import type { PlanTerms, PlanTier } from "@/lib/api/types";
import { formatCents } from "@/lib/format";
import { PLAN_CARD_TEXT } from "./strings";

export interface CardPrice {
  amount: string;
  unit: string;
}

const words = PLAN_CARD_TEXT;

export function cardPrice(terms: PlanTerms, trialDays: number): CardPrice {
  if (terms.pricing === "free") return { amount: words.free, unit: words.trialLength(trialDays) };
  return { amount: words.custom, unit: words.customUnit };
}

export function limitLines(terms: PlanTerms): string[] {
  return [words.users(terms.max_users), words.providers(terms.max_providers), words.everything];
}

export function tierPrice(tier: PlanTier, rateCents: number = tier.rate_cents): CardPrice {
  return { amount: formatCents(rateCents), unit: words.perChart };
}

export function tierLines(tier: PlanTier): string[] {
  return tier.checks.map((check) => CHECK_TEXT.labels[check]);
}

export function listedPlans(terms: readonly PlanTerms[]): PlanTerms[] {
  return terms.filter((plan) => plan.pricing !== "per_chart");
}
