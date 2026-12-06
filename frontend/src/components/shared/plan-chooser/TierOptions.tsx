import { PlanCard } from "@/components/shared/plan-cards/PlanCard";
import { TierCard } from "@/components/shared/plan-cards/TierCard";
import { StatusDot } from "@/components/ui/StatusDot";
import type { PlanCatalog, PlanTerms, ServiceUsage } from "@/lib/api/types";
import { PLAN_LABELS } from "@/lib/labels";
import { ContactSales } from "./ContactSales";
import { PLAN_CHOOSER_TEXT } from "./strings";

interface TierOptionsProps {
  catalog: PlanCatalog;
  service: ServiceUsage | null;
}

const GRID = "grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-3";

function Current() {
  return <StatusDot tone="ok">{PLAN_CHOOSER_TEXT.current}</StatusDot>;
}

function EnterpriseCard({ terms, catalog, service }: { terms: PlanTerms; catalog: PlanCatalog; service: ServiceUsage | null }) {
  const own = service?.enterprise ? catalog.tiers.find((tier) => tier.tier === service.tier) : undefined;
  if (!service || !own) {
    return (
      <PlanCard terms={terms} trialDays={catalog.trial_days}>
        <ContactSales />
      </PlanCard>
    );
  }
  return (
    <TierCard tier={own} rateCents={service.rate_cents} title={PLAN_LABELS[terms.key]}>
      <Current />
    </TierCard>
  );
}

export function TierOptions({ catalog, service }: TierOptionsProps) {
  const current = service && !service.enterprise ? service.tier : null;
  return (
    <div className={GRID}>
      {catalog.tiers.map((tier) => (
        <TierCard key={tier.tier} tier={tier}>
          {tier.tier === current ? <Current /> : null}
        </TierCard>
      ))}
      {catalog.plans
        .filter((terms) => terms.pricing === "custom")
        .map((terms) => (
          <EnterpriseCard key={terms.key} terms={terms} catalog={catalog} service={service} />
        ))}
    </div>
  );
}
