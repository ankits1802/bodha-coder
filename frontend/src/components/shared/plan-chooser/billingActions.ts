import type { BillingProvider, RedirectLink, ServiceTier } from "@/lib/api/types";

export interface BillingActions {
  checkout: (tier: ServiceTier, provider?: BillingProvider) => Promise<RedirectLink>;
  confirmPayPal: (setupToken: string, state: string) => Promise<void>;
  changeTier: ((tier: ServiceTier) => Promise<void>) | null;
  portal: () => Promise<RedirectLink>;
  cancel: () => Promise<void>;
}
