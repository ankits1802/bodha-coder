"use client";

import { ClaimChecksPanel } from "@/components/shared/claim-checks/ClaimChecksPanel";
import { claimCheckSummary } from "@/components/shared/claim-checks/claimCheckItems";
import { CLAIM_CHECK_TEXT } from "@/components/shared/claim-checks/strings";
import { useClaimChecks } from "@/components/shared/claim-checks/useClaimChecks";
import { DayBannerView } from "@/components/shared/day-checks/DayBannerView";
import { daySummary, isQuietDay } from "@/components/shared/day-checks/dayFacts";
import { DAY_TEXT } from "@/components/shared/day-checks/strings";
import { useNoteDay } from "@/components/shared/day-checks/useNoteDay";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { SECTIONS } from "../reviewTabs";
import { DetailRow } from "./DetailRow";

export function ClaimChecksSection({ noteId, claim }: { noteId: string; claim: string[] }) {
  const checks = useClaimChecks(noteId, claim);
  const aside = checks.state.status === "success" ? claimCheckSummary(checks.state.data) : null;
  return (
    <DetailRow id={SECTIONS.claims} title={CLAIM_CHECK_TEXT.heading} aside={aside}>
      <ClaimChecksPanel checks={checks} />
    </DetailRow>
  );
}

export function DaySection({ noteId }: { noteId: string }) {
  const day = useNoteDay(noteId);
  const { state } = day;
  if (state.status === "loading") return null;
  if (state.status === "error") {
    const retry = (
      <Button size="sm" onClick={day.reload}>
        {DAY_TEXT.retry}
      </Button>
    );
    return (
      <DetailRow id={SECTIONS.day} title={DAY_TEXT.title} aside={DAY_TEXT.failed}>
        <InlineAlert tone="bad" action={retry}>
          {DAY_TEXT.failed}
        </InlineAlert>
      </DetailRow>
    );
  }
  if (isQuietDay(state.data)) return null;
  return (
    <DetailRow id={SECTIONS.day} title={DAY_TEXT.title} aside={daySummary(state.data)}>
      <DayBannerView day={state.data} noteId={noteId} />
    </DetailRow>
  );
}
