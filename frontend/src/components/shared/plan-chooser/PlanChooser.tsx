"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { useAction } from "@/hooks/useAction";
import type { BillingProvider, PlanCatalog, ServiceTier } from "@/lib/api/types";
import type { BillingActions } from "./billingActions";
import { initialTier, isSubscribed, type ChooserStatus } from "./chooserModel";
import { leaveFor } from "./leaveFor";
import { ManageBilling } from "./ManageBilling";
import { PLAN_CHOOSER_TEXT } from "./strings";
import { TierOptions } from "./TierOptions";

interface PlanChooserProps {
  status: ChooserStatus;
  catalog: PlanCatalog;
  actions: BillingActions;
  tier: ServiceTier | null;
  arrangedRate: number | null;
  onChanged: () => void;
}

const words = PLAN_CHOOSER_TEXT;

export function PlanChooser({ status, catalog, actions, tier, arrangedRate, onChanged }: PlanChooserProps) {
  const subscription = isSubscribed(status) ? status.subscription : null;
  const [chosen, setChosen] = useState<ServiceTier>(() => initialTier(tier));
  const offered = catalog.providers;
  const [payWith, setPayWith] = useState<BillingProvider | null>(offered[0] ?? null);
  const checkout = useAction(async () => {
    const link = offered.length > 1 && payWith ? await actions.checkout(chosen, payWith) : await actions.checkout(chosen);
    leaveFor(link.url);
  });
  const change = useAction(async (next: ServiceTier) => {
    await actions.changeTier?.(next);
    onChanged();
  });
  const choosing = actions.changeTier !== null && arrangedRate === null;
  const available = catalog.providers.length > 0;
  const error = checkout.error ?? change.error;

  return (
    <section aria-labelledby="plans-heading" className="flex flex-col gap-4">
      <h2 id="plans-heading" className="m-0 text-title3 font-semibold tracking-headline">
        {words.plansHeading}
      </h2>
      <TierOptions catalog={catalog} current={tier} arrangedRate={arrangedRate} chosen={choosing ? chosen : null} onChoose={choosing ? setChosen : null} />
      {arrangedRate !== null ? <p className="m-0 text-subhead text-secondary">{words.arranged}</p> : null}
      {error ? <InlineAlert tone="bad">{error}</InlineAlert> : null}
      {subscription ? (
        <>
          {choosing && chosen !== tier ? (
            <Button className="self-start" pending={change.pending} onClick={() => void change.run(chosen)}>
              {words.changeTier}
            </Button>
          ) : null}
          <ManageBilling subscription={subscription} actions={actions} onChanged={onChanged} />
        </>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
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
