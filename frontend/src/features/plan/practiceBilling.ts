import type { BillingActions } from "@/components/shared/plan-chooser/billingActions";
import { cancelSubscription, chooseTier, confirmPayPal, openBillingPortal, startCheckout } from "@/lib/api/plan";

export const PRACTICE_BILLING: BillingActions = {
  checkout: (tier, provider) => (provider ? startCheckout(tier, provider) : startCheckout(tier)),
  confirmPayPal: (setupToken, state) => confirmPayPal(setupToken, state),
  changeTier: (tier) => chooseTier(tier),
  portal: () => openBillingPortal(),
  cancel: () => cancelSubscription(),
};
