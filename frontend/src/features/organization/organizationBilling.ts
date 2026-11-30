import type { BillingActions } from "@/components/shared/plan-chooser/billingActions";
import {
  cancelOrganizationSubscription,
  confirmOrganizationPayPal,
  openOrganizationPortal,
  startOrganizationCheckout,
} from "@/lib/api/organizations";

export function organizationBilling(organizationId: string): BillingActions {
  return {
    checkout: (_tier, provider) => (provider ? startOrganizationCheckout(organizationId, provider) : startOrganizationCheckout(organizationId)),
    confirmPayPal: (setupToken, state) => confirmOrganizationPayPal(organizationId, setupToken, state),
    changeTier: null,
    portal: () => openOrganizationPortal(organizationId),
    cancel: () => cancelOrganizationSubscription(organizationId),
  };
}
