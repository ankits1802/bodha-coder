"use client";

import { useId } from "react";
import { PlanCard } from "@/components/shared/plan-cards/PlanCard";
import { TierCard } from "@/components/shared/plan-cards/TierCard";
import { OPTION_CARD } from "@/components/ui/RadioOption";
import { StatusDot } from "@/components/ui/StatusDot";
import type { PlanCatalog, PlanTier, ServiceTier } from "@/lib/api/types";
import { SERVICE_TIER_LABELS } from "@/lib/labels";
import { ContactSales } from "./ContactSales";
import { PLAN_CHOOSER_TEXT } from "./strings";

interface TierOptionsProps {
  catalog: PlanCatalog;
  current: ServiceTier | null;
  arrangedRate: number | null;
  chosen: ServiceTier | null;
  onChoose: ((tier: ServiceTier) => void) | null;
}

const GRID = "grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-4";

function Current({ shown }: { shown: boolean }) {
  return shown ? <StatusDot tone="ok">{PLAN_CHOOSER_TEXT.current}</StatusDot> : null;
}

function ChoosableTier({ tier, group, checked, current, rate, onChoose }: {
  tier: PlanTier;
  group: string;
  checked: boolean;
  current: boolean;
  rate: number | undefined;
  onChoose: () => void;
}) {
  const id = useId();
  const title = (
    <label htmlFor={id} className="cursor-pointer after:absolute after:inset-0 after:rounded-panel">
      {SERVICE_TIER_LABELS[tier.tier]}
    </label>
  );
  return (
    <TierCard tier={tier} rateCents={rate} title={title} detailsId={`${id}-details`} className={OPTION_CARD}>
      <input
        id={id}
        type="radio"
        name={group}
        value={tier.tier}
        checked={checked}
        onChange={onChoose}
        aria-describedby={`${id}-details`}
        className="sr-only"
      />
      <Current shown={current} />
    </TierCard>
  );
}

export function TierOptions({ catalog, current, arrangedRate, chosen, onChoose }: TierOptionsProps) {
  const group = useId();
  const rateOf = (tier: PlanTier) => (arrangedRate !== null && tier.tier === current ? arrangedRate : undefined);
  const tiers = catalog.tiers.map((tier) =>
    onChoose && chosen !== null ? (
      <ChoosableTier
        key={tier.tier}
        tier={tier}
        group={group}
        checked={chosen === tier.tier}
        current={current === tier.tier}
        rate={rateOf(tier)}
        onChoose={() => onChoose(tier.tier)}
      />
    ) : (
      <TierCard key={tier.tier} tier={tier} rateCents={rateOf(tier)}>
        <Current shown={current === tier.tier} />
      </TierCard>
    ),
  );
  const enterprise = catalog.plans
    .filter((terms) => terms.pricing === "custom")
    .map((terms) => (
      <PlanCard key={terms.key} terms={terms} trialDays={catalog.trial_days}>
        <ContactSales />
      </PlanCard>
    ));
  if (!onChoose || chosen === null) return <div className={GRID}>{[...tiers, ...enterprise]}</div>;
  return (
    <div className={GRID}>
      <fieldset className="contents m-0 border-0 p-0">
        <legend className="sr-only">{PLAN_CHOOSER_TEXT.tiersLabel}</legend>
        {tiers}
      </fieldset>
      {enterprise}
    </div>
  );
}
