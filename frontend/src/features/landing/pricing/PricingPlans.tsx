"use client";

import { PlanCard } from "@/components/shared/plan-cards/PlanCard";
import { listedPlans } from "@/components/shared/plan-cards/planPrice";
import { TierCard } from "@/components/shared/plan-cards/TierCard";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { SIGN_UP_PATH } from "@/lib/api/auth";
import type { PlanCatalog, PlanTerms } from "@/lib/api/types";
import { DemoRequestButton } from "../DemoRequestButton";
import { StartTrialButton } from "../StartTrialButton";
import { LANDING_TEXT } from "../strings";
import { CatalogView } from "./CatalogView";
import { PRICING_TEXT } from "./strings";

function PlanAction({ terms }: { terms: PlanTerms }) {
  if (terms.pricing === "custom") return <DemoRequestButton size="md" />;
  return <StartTrialButton size="md" label={LANDING_TEXT.startTrial} />;
}

function PlanGrid({ catalog }: { catalog: PlanCatalog }) {
  const [trial, ...others] = listedPlans(catalog.plans);
  return (
    <section aria-label={PRICING_TEXT.plansLabel} className="grid w-full gap-5 text-left sm:grid-cols-2 lg:grid-cols-3">
      {trial ? (
        <PlanCard terms={trial} trialDays={catalog.trial_days}>
          <PlanAction terms={trial} />
        </PlanCard>
      ) : null}
      {catalog.tiers.map((tier) => (
        <TierCard key={tier.tier} tier={tier}>
          <ButtonLink href={SIGN_UP_PATH} size="md" shape="pill">
            {LANDING_TEXT.startTrial}
          </ButtonLink>
        </TierCard>
      ))}
      {others.map((terms) => (
        <PlanCard key={terms.key} terms={terms} trialDays={catalog.trial_days}>
          <PlanAction terms={terms} />
        </PlanCard>
      ))}
    </section>
  );
}

export function PricingPlans({ catalog }: { catalog: PlanCatalog | null }) {
  return <CatalogView catalog={catalog}>{(data) => <PlanGrid catalog={data} />}</CatalogView>;
}
