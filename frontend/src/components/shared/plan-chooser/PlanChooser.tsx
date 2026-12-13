"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { useAction } from "@/hooks/useAction";
import type { BillingProvider, PlanCatalog, ServiceTier, ServiceUsage } from "@/lib/api/types";
import { SERVICE_TIER_LABELS } from "@/lib/labels";
import type { BillingActions } from "./billingActions";
import { checkoutTiers, isSubscribed, moveTarget, type ChooserStatus } from "./chooserModel";
import { leaveFor } from "./leaveFor";
import { ManageBilling } from "./ManageBilling";
import { PLAN_CHOOSER_TEXT } from "./strings";
import { TierOptions } from "./TierOptions";

interface PlanChooserProps {
  status: ChooserStatus;
  catalog: PlanCatalog;
  actions: BillingActions;
  service: ServiceUsage | null;
  onChanged: () => void;
}

const words = PLAN_CHOOSER_TEXT;

export function PlanChooser({ status, catalog, actions, service, onChanged }: PlanChooserProps) {
  const subscription = isSubscribed(status) ? status.subscription : null;
  const tiers = checkoutTiers(catalog, service);
  const [chosen, setChosen] = useState<ServiceTier | null>(null);
  const tier = chosen && tiers.includes(chosen) ? chosen : tiers[0];
  const target = actions.changeTier ? moveTarget(catalog, service) : null;
  const offered = catalog.providers;
  const [payWith, setPayWith] = useState<BillingProvider | null>(offered[0] ?? null);
  const checkout = useAction(async () => {
    const link = offered.length > 1 && payWith ? await actions.checkout(tier, payWith) : await actions.checkout(tier);
    leaveFor(link.url);
  });
  const change = useAction(async (next: ServiceTier) => {
    await actions.changeTier?.(next);
    onChanged();
  });
  const available = catalog.providers.length > 0;
  const error = checkout.error ?? change.error;

  return (
    <section aria-labelledby="plans-heading" className="flex flex-col gap-4">
      <SectionHeader id="plans-heading" title={words.plansHeading} />
      <TierOptions catalog={catalog} service={service} />
      {service?.custom_rate ? <p className="m-0 text-subhead text-secondary">{words.arranged}</p> : null}
      {error ? <InlineAlert tone="bad">{error}</InlineAlert> : null}
      {subscription ? (
        <>
          {target ? (
            <Button className="self-start" pending={change.pending} onClick={() => void change.run(target)}>
              {words.moveTo(SERVICE_TIER_LABELS[target])}
            </Button>
          ) : null}
          <ManageBilling subscription={subscription} actions={actions} onChanged={onChanged} />
        </>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          {tiers.length > 1 ? (
            <SegmentedControl<ServiceTier>
              label={words.tierChoice}
              value={tier}
              onChange={setChosen}
              segments={tiers.map((value) => ({ value, label: SERVICE_TIER_LABELS[value] }))}
            />
          ) : null}
          {offered.length > 1 && payWith ? (
            <SegmentedControl<BillingProvider>
              label={words.payWith}
              value={payWith}
              onChange={setPayWith}
              segments={offered.map((provider) => ({ value: provider, label: words.paidBy[provider] }))}
            />
          ) : null}
          <Button variant="primary" disabled={!available} pending={checkout.pending} onClick={() => void checkout.run()}>
            {words.choose}
          </Button>
          {!available ? <span className="text-subhead text-secondary">{words.unavailable}</span> : null}
        </div>
      )}
    </section>
  );
}
