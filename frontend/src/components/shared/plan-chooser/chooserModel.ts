import type { StatusTone } from "@/components/ui/StatusDot";
import type { BillingStatus, PlanCatalog, PlanStanding, PlanStatus, ServiceTier, ServiceUsage } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { PLAN_CHOOSER_TEXT } from "./strings";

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

export function standingLine(status: DatedStanding, daysLeft?: string): string {
  const dated = status.renews_on ? words.dated[status.standing](formatCalendarDay(status.renews_on, "year")) : words.standings[status.standing];
  return daysLeft ? `${dated} · ${daysLeft}` : dated;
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
