"use client";

import { cardPrice, tierPrice, type CardPrice } from "@/components/shared/plan-cards/planPrice";
import type { PlanCatalog, PlanTerms } from "@/lib/api/types";
import { PLAN_LABELS, SERVICE_TIER_LABELS } from "@/lib/labels";
import { cssVars } from "../motion/cssVars";
import { CatalogView } from "./CatalogView";
import { PRICING_TEXT } from "./strings";

interface TeaserItem {
  key: string;
  title: string;
  price: CardPrice;
  free: boolean;
}

function TeaserPlan({ item, index }: { item: TeaserItem; index: number }) {
  return (
    <li data-reveal="" style={cssVars({ "--delay": `${index * 90}ms` })} className="flex min-w-0 flex-col rounded-panel bg-surface p-5 shadow-panel">
      <h3 className="m-0 text-headline font-semibold tracking-headline">{item.title}</h3>
      <p className="mt-3 mb-0 flex flex-col">
        <span className="text-stat font-bold tracking-title tabular-nums">{item.price.amount}</span>
        <span className="text-footnote text-secondary">{item.price.unit}</span>
      </p>
      {item.free ? <p className="mt-1 mb-0 text-footnote text-secondary">{PRICING_TEXT.teaser.noCard}</p> : null}
    </li>
  );
}

function planItems(catalog: PlanCatalog, pricing: PlanTerms["pricing"]): TeaserItem[] {
  return catalog.plans
    .filter((terms) => terms.pricing === pricing)
    .map((terms) => ({ key: terms.key, title: PLAN_LABELS[terms.key], price: cardPrice(terms, catalog.trial_days), free: pricing === "free" }));
}

function teaserItems(catalog: PlanCatalog): TeaserItem[] {
  const tiers = catalog.tiers.map((tier) => ({ key: tier.tier, title: SERVICE_TIER_LABELS[tier.tier], price: tierPrice(tier), free: false }));
  return [...planItems(catalog, "free"), ...tiers, ...planItems(catalog, "custom")];
}

function PlanList({ catalog }: { catalog: PlanCatalog }) {
  return (
    <ul aria-label={PRICING_TEXT.plansLabel} className="m-0 grid list-none gap-3 p-0 sm:grid-cols-3">
      {teaserItems(catalog).map((item, index) => (
        <TeaserPlan key={item.key} item={item} index={index} />
      ))}
    </ul>
  );
}

export function TeaserPlans({ catalog }: { catalog: PlanCatalog | null }) {
  return <CatalogView catalog={catalog}>{(data) => <PlanList catalog={data} />}</CatalogView>;
}
