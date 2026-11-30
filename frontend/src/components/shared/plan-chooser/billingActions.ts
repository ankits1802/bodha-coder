import type { RedirectLink, ServiceTier } from "@/lib/api/types";

export interface BillingActions {
  checkout: (tier: ServiceTier) => Promise<RedirectLink>;
  changeTier: ((tier: ServiceTier) => Promise<void>) | null;
  portal: () => Promise<RedirectLink>;
  cancel: () => Promise<void>;
}
