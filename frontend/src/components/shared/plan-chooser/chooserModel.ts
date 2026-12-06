import type { StatusTone } from "@/components/ui/StatusDot";
import type { BillingStatus, PlanCatalog, PlanStanding, PlanStatus, ServiceTier, ServiceUsage } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { PLAN_CHOOSER_TEXT } from "./strings";

export interface DateFact {
  label: string;
  value: string;
}

export type ChooserStatus = Pick<PlanStatus, "plan" | "subscription">;
export type DatedStanding = Pick<PlanStatus, "renews_on" | "standing">;

const STANDING_TONES: Record<PlanStanding, StatusTone> = {
  trial: "low",
  active: "ok",
  past_due: "warn",
  canceling: "warn",
  canceled: "bad",
  ended: "bad",
  managed: "ok",
};

const LIVE: readonly BillingStatus[] = ["active", "past_due"];
const words = PLAN_CHOOSER_TEXT;
const DEFAULT_TIER: ServiceTier = "complete";

export function standingView(standing: PlanStanding): { tone: StatusTone; label: string } {
  return { tone: STANDING_TONES[standing], label: words.standings[standing] };
}

export function dateFact(status: DatedStanding): DateFact | null {
  if (!status.renews_on) return null;
  const value = formatCalendarDay(status.renews_on, "year");
  if (status.standing === "trial") return { label: words.facts.trialEnds, value };
  if (status.standing === "past_due") return { label: words.facts.accessUntil, value };
  if (status.standing === "canceling" || status.standing === "canceled") return { label: words.facts.ends, value };
  if (status.standing === "ended") return { label: words.facts.ended, value };
  return { label: words.facts.renews, value };
}

export function isSubscribed(status: ChooserStatus): boolean {
  return status.subscription !== null && LIVE.includes(status.subscription.status);
}

function offeredTiers(catalog: PlanCatalog): ServiceTier[] {
  return catalog.tiers.map((tier) => tier.tier);
}

export function checkoutTiers(catalog: PlanCatalog, service: ServiceUsage | null): [ServiceTier, ...ServiceTier[]] {
  const offered = offeredTiers(catalog);
  if (service?.custom_rate) return [service.tier];
  const kept = service && !offered.includes(service.tier) ? [service.tier] : [];
  const [first = DEFAULT_TIER, ...rest] = [...kept, ...offered];
  return [first, ...rest];
}

export function moveTarget(catalog: PlanCatalog, service: ServiceUsage | null): ServiceTier | null {
  const offered = offeredTiers(catalog);
  if (!service || service.custom_rate || offered.includes(service.tier)) return null;
  return offered[0] ?? null;
}
