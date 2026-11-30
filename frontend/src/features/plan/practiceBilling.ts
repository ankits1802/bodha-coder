import type { BillingActions } from "@/components/shared/plan-chooser/billingActions";
import { cancelSubscription, chooseTier, openBillingPortal, startCheckout } from "@/lib/api/plan";

export const PRACTICE_BILLING: BillingActions = {
  checkout: (tier) => startCheckout(tier),
  changeTier: (tier) => chooseTier(tier),
  portal: () => openBillingPortal(),
  cancel: () => cancelSubscription(),
};
