import { tierLines } from "@/components/shared/plan-cards/planPrice";
import { PLAN_CARD_TEXT } from "@/components/shared/plan-cards/strings";
import { SHARED_TEXT } from "@/components/shared/strings";
import type { PlanCatalog, PlanTier } from "@/lib/api/types";
import { SERVICE_TIER_LABELS } from "@/lib/labels";

type JsonLd = Record<string, unknown>;

const CURRENCY = "USD";
const ONE_UNIT = "C62";
const CENTS_PER_DOLLAR = 100;

function productFor(tier: PlanTier, pageUrl: string): JsonLd {
  const price = (tier.rate_cents / CENTS_PER_DOLLAR).toFixed(2);
  return {
    "@type": "Product",
    name: `${SHARED_TEXT.brand} ${SERVICE_TIER_LABELS[tier.tier]}`,
    description: tierLines(tier).join(". "),
    brand: { "@type": "Brand", name: SHARED_TEXT.brand },
    offers: [
      {
        "@type": "Offer",
        url: pageUrl,
        price,
        priceCurrency: CURRENCY,
        priceSpecification: {
          "@type": "UnitPriceSpecification",
          price,
          priceCurrency: CURRENCY,
          unitText: PLAN_CARD_TEXT.perChart,
          referenceQuantity: { "@type": "QuantitativeValue", value: 1, unitCode: ONE_UNIT },
        },
      },
    ],
  };
}

export function pricingJsonLd(catalog: PlanCatalog, pageUrl: string): JsonLd {
  return { "@context": "https://schema.org", "@graph": catalog.tiers.map((tier) => productFor(tier, pageUrl)) };
}

export function scriptSafeJson(value: unknown): string {
  return JSON.stringify(value).replace(/</g, "\\u003c");
}
