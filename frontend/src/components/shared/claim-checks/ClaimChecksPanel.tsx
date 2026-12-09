"use client";

import { RemoteView } from "@/components/ui/RemoteView";
import type { Remote } from "@/hooks/useRemote";
import type { ClaimChecks } from "@/lib/api/types";
import { ClaimCheckList } from "./ClaimCheckList";
import { claimCheckItems } from "./claimCheckItems";
import { CLAIM_CHECK_TEXT } from "./strings";

const REMOTE_TEXT = { loading: CLAIM_CHECK_TEXT.loading, empty: CLAIM_CHECK_TEXT.clean, retry: CLAIM_CHECK_TEXT.retry };

export function ClaimChecksPanel({ checks }: { checks: Remote<ClaimChecks> }) {
  return (
    <RemoteView state={checks.state} text={REMOTE_TEXT} onRetry={checks.reload}>
      {(data) => <ClaimCheckList items={claimCheckItems(data)} />}
    </RemoteView>
  );
}
