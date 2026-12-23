"use client";

import { useNoteDetail } from "@/components/shared/noteDetail";
import { noteStatus } from "@/components/shared/noteStatus";
import { SHARED_TEXT } from "@/components/shared/strings";
import { Panel } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { placeName, type PlaceNames } from "@/hooks/usePlaceNames";
import type { ComplianceRow } from "@/lib/api/types";
import { formatCalendarDay, formatDueIn } from "@/lib/format";
import { caseFacts } from "../complianceKinds";
import { COMPLIANCE_TEXT } from "../strings";
import { CaseActions } from "./CaseActions";
import { CaseFactsView } from "./CaseFactsView";

const REMOTE_TEXT = { loading: COMPLIANCE_TEXT.loadingCase, empty: COMPLIANCE_TEXT.emptyKind, retry: COMPLIANCE_TEXT.retry };

interface FeaturedCaseProps {
  row: ComplianceRow;
  placeNames: PlaceNames;
  canDecide: boolean;
  onDecided: (message: string) => void;
}

export function FeaturedCase({ row, placeNames, canDecide, onDecided }: FeaturedCaseProps) {
  const detail = useNoteDetail(row.id);
  const status = noteStatus(row);
  const note = detail.state.status === "success" ? detail.state.data : null;
  const facts = note ? caseFacts(note, row) : null;
  return (
    <Panel as="article" aria-labelledby={`case-${row.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-hairline px-inset py-4.5">
        <span className="flex flex-col gap-0.5">
          <h2 id={`case-${row.id}`} className="m-0 font-sans text-headline font-semibold tracking-headline">
            {row.patient_name ?? row.file_name}
          </h2>
          <span className="text-subhead text-secondary">
            {SHARED_TEXT.noteRow.meta(row.provider_name, placeName(placeNames, row.place_code) ?? row.place_code, formatCalendarDay(row.service_date))}
          </span>
        </span>
        <span className="flex items-center gap-4.5">
          <StatusDot tone={status.tone}>{status.label}</StatusDot>
          <span className="text-secondary tabular-nums">
            <span className="sr-only">{SHARED_TEXT.noteRow.dueIn} </span>
            {formatDueIn(row.due_at).text}
          </span>
        </span>
      </div>
      <RemoteView state={detail.state} text={REMOTE_TEXT} onRetry={detail.reload}>
        {(loaded) => <CaseFactsView facts={caseFacts(loaded, row)} />}
      </RemoteView>
      <CaseActions
        noteId={row.id}
        facts={facts}
        claimVersion={note?.claim_version ?? null}
        canDecide={canDecide}
        onDecided={onDecided}
        onRefused={detail.reload}
      />
    </Panel>
  );
}
