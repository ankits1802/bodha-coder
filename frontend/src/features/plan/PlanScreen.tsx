"use client";

import { isSubscribed } from "@/components/shared/plan-chooser/chooserModel";
import { PlanChooser } from "@/components/shared/plan-chooser/PlanChooser";
import { useCheckoutReturn } from "@/components/shared/plan-chooser/useCheckoutReturn";
import { usePayPalReturn } from "@/components/shared/plan-chooser/usePayPalReturn";
import { ServiceUsageGrid } from "@/components/shared/service-tier/ServiceUsageGrid";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { usePlanCatalog } from "@/hooks/usePlanCatalog";
import { usePlanStatus } from "@/hooks/usePlanStatus";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useSession } from "@/lib/session/useSession";
import { BilledByOrganization } from "./BilledByOrganization";
import { PlanSummary } from "./PlanSummary";
import { PRACTICE_BILLING } from "./practiceBilling";
import { PLAN_TEXT } from "./strings";

const TEXT = { loading: PLAN_TEXT.loading, empty: PLAN_TEXT.loading, retry: PLAN_TEXT.retry };

export function PlanScreen() {
  const status = usePlanStatus();
  const catalog = usePlanCatalog();
  const checkout = useQueryParams().get("checkout");
  const billingOnly = useSession().user?.billing_only === true;
  const subscribed = status.state.status === "success" && isSubscribed(status.state.data);
  useCheckoutReturn({ done: checkout === "done", billingOnly, subscribed, reload: status.reload });
  const paypal = usePayPalReturn(PRACTICE_BILLING.confirmPayPal);

  return (
    <>
      <PageHeader title={PLAN_TEXT.title} />
      {billingOnly ? <InlineAlert tone="bad">{PLAN_TEXT.ended}</InlineAlert> : null}
      {checkout === "done" ? <InlineAlert tone="ok">{PLAN_TEXT.checkout.done}</InlineAlert> : null}
      {checkout === "cancelled" ? <InlineAlert tone="warn">{PLAN_TEXT.checkout.cancelled}</InlineAlert> : null}
      {paypal.pending ? (
        <p role="status" className="m-0">
          <StatusDot tone="neutral">{PLAN_TEXT.checkout.confirmingPayPal}</StatusDot>
        </p>
      ) : null}
      {paypal.error ? <InlineAlert tone="bad">{paypal.error}</InlineAlert> : null}
      <RemoteView state={status.state} text={TEXT} onRetry={status.reload}>
        {(current) => (
          <>
            <PlanSummary status={current} />
            <ServiceUsageGrid usage={current.service} trial={current.standing === "trial"} />
            {current.organization ? (
              <BilledByOrganization organization={current.organization} />
            ) : (
              <RemoteView state={catalog.state} text={TEXT} onRetry={catalog.reload}>
                {(plans) => (
                  <PlanChooser status={current} catalog={plans} actions={PRACTICE_BILLING} service={current.service} onChanged={status.reload} />
                )}
              </RemoteView>
            )}
          </>
        )}
      </RemoteView>
    </>
  );
}
