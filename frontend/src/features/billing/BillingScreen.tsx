"use client";

import { useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { SHARED_TEXT } from "@/components/shared/strings";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { Pager, offsetFrom } from "@/components/ui/Pager";
import { RemoteView } from "@/components/ui/RemoteView";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote } from "@/hooks/useRemote";
import { useUsageTask } from "@/hooks/useUsageTask";
import { getBilling } from "@/lib/api/billing";
import type { BillingRow, BillingShow } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { BILLING_SHOWS, DEFAULT_BILLING_SHOW, isBillingShow } from "./billingRows";
import { BillingStats } from "./components/BillingStats";
import { BillingTable } from "./components/BillingTable";
import { ClaimDetailsDialog } from "./components/ClaimDetailsDialog";
import { ClaimFiles } from "./components/ClaimFiles";
import { ExportClaimLines } from "./components/ExportClaimLines";
import { ExportFiles } from "./components/ExportFiles";
import { SendClaims } from "./components/SendClaims";
import { BILLING_TEXT } from "./strings";

const REMOTE_TEXT = { loading: BILLING_TEXT.loading, empty: BILLING_TEXT.empty, retry: BILLING_TEXT.retry };
const SEGMENTS = BILLING_SHOWS.map((value) => ({ value, label: BILLING_TEXT.show[value] }));

function BillingContent({ linked }: { linked: boolean }) {
  const params = useQueryParams();
  const showParam = params.get("show");
  const show: BillingShow = isBillingShow(showParam) ? showParam : DEFAULT_BILLING_SHOW;
  const offset = offsetFrom(params.get("offset"));
  const billing = useRemote(`billing:${show}:${offset}`, () => getBilling(show, offset));
  const [notice, setNotice] = useState<string | null>(null);
  const [detailsRow, setDetailsRow] = useState<BillingRow | null>(null);
  const [sentRound, setSentRound] = useState(0);
  const usage = useUsageTask("billing_export");
  const page = billing.state.status === "success" ? billing.state.data : null;
  const listed = page !== null && (page.items.length > 0 || page.offset > 0);
  const clearinghouse = page?.clearinghouse ?? null;

  function finished(message: string): void {
    usage.complete();
    setNotice(message);
    setSentRound((round) => round + 1);
    billing.reload();
  }
  const filter = (
    <div className="self-start">
      <SegmentedControl
        label={BILLING_TEXT.showLabel}
        value={show}
        segments={SEGMENTS}
        onChange={(value) => params.update({ show: value === DEFAULT_BILLING_SHOW ? null : value, offset: null })}
      />
    </div>
  );

  return (
    <>
      <PageHeader
        title={BILLING_TEXT.title}
        subtitle={page ? BILLING_TEXT.subtitle(formatCount(page.total)) : undefined}
        actions={
          show === DEFAULT_BILLING_SHOW && page && page.items.length > 0 ? (
            <span className="flex flex-wrap items-center justify-end gap-2">
              {clearinghouse ? <SendClaims clearinghouse={clearinghouse} rows={page.items} onDone={finished} /> : null}
              <ExportClaimLines
                visits={Math.min(page.total, page.limit)}
                variant={clearinghouse ? "secondary" : "primary"}
                onExported={finished}
              />
            </span>
          ) : null
        }
      />
      {notice ? <InlineAlert tone="ok">{notice}</InlineAlert> : null}
      {page && listed ? <BillingStats billing={page} linked={linked} /> : null}
      {filter}
      <RemoteView panel state={billing.state} text={REMOTE_TEXT} isEmpty={(data) => data.items.length === 0 && data.offset === 0} onRetry={billing.reload}>
        {(data) => (
          <>
            <BillingTable rows={data.items} showClaims={data.clearinghouse !== null} onDetails={setDetailsRow} />
            <Pager
              offset={data.offset}
              pageSize={data.page_size}
              shown={data.items.length}
              total={data.total}
              text={SHARED_TEXT.pager}
              onOffset={(next) => params.update({ offset: next > 0 ? String(next) : null })}
            />
          </>
        )}
      </RemoteView>
      {clearinghouse && show !== "all" ? <ClaimFiles refresh={sentRound} /> : null}
      {show === "exported" ? <ExportFiles /> : null}
      {detailsRow ? (
        <ClaimDetailsDialog
          row={detailsRow}
          onClose={() => setDetailsRow(null)}
          onSaved={() => {
            setDetailsRow(null);
            billing.reload();
          }}
        />
      ) : null}
    </>
  );
}

export function BillingScreen() {
  const { user } = useSession();
  return <AreaGuard area="billing">{user ? <BillingContent linked={canReach(user, "billing")} /> : null}</AreaGuard>;
}
