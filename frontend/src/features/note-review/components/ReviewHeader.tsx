"use client";

import { useSearchParams } from "next/navigation";
import { BackLink } from "@/components/ui/BackLink";
import type { BatchRef, EmAction, NoteDetail } from "@/lib/api/types";
import { queueBatchPath } from "@/lib/paths";
import { levelUnread, readAgainReason, type ReviewPermissions } from "../permissions";
import type { ReviewActions } from "../useReviewActions";
import { AuditLine } from "./AuditLine";
import { CompactReviewHeader } from "./CompactReviewHeader";
import { NoteHeading } from "./NoteHeading";
import { NoteTools } from "./NoteTools";
import { SampleBar } from "./SampleBar";
import { StatusBanner } from "./StatusBanner";

interface ReviewHeaderProps {
  detail: NoteDetail;
  placeLabel: string;
  permissions: ReviewPermissions;
  actions: ReviewActions;
  compact: boolean;
  onExpand: () => void;
  onReload: () => void;
}

function emActionOf(detail: NoteDetail): EmAction | null {
  const action = detail.findings.find((finding) => finding.kind === "em")?.action;
  return action ? (action as EmAction) : null;
}

export function BatchBackLink({ batch, projectId }: { batch: BatchRef; projectId: string | null }) {
  const params = useSearchParams();
  const view = { lane: params.get("lane"), reason: params.get("reason"), project: projectId };
  return <BackLink href={queueBatchPath(batch.id, view)}>{batch.name}</BackLink>;
}

export function ReviewHeader({ detail, placeLabel, permissions, actions, compact, onExpand, onReload }: ReviewHeaderProps) {
  const unread = detail.note.status === "ready" && levelUnread(detail);
  const canReadAgain = permissions.retry || (unread && permissions.readAgain);
  const banner = (
    <StatusBanner
      note={detail.note}
      reason={detail.failure}
      onRetry={canReadAgain ? () => void actions.retry() : null}
      retryPending={actions.pending}
      canRestore={permissions.restore}
      onRestored={onReload}
      levelUnread={unread}
    />
  );
  if (compact) return <CompactReviewHeader note={detail.note} emAction={emActionOf(detail)} banner={banner} onExpand={onExpand} />;
  return (
    <div data-usage-step="summary" className="flex flex-none flex-col gap-3.5 bg-surface px-4 pt-5 pb-4 sm:px-7">
      {detail.batch ? <BatchBackLink batch={detail.batch} projectId={detail.note.project?.id ?? null} /> : null}
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <NoteHeading note={detail.note} placeLabel={placeLabel} emAction={emActionOf(detail)} />
        <NoteTools
          note={detail.note}
          permissions={permissions}
          readAgain={readAgainReason(detail)}
          pending={actions.pending}
          onVisitType={(visitType) => void actions.changeVisitType(visitType)}
          onReadAgain={() => void actions.retry()}
          onReopen={permissions.reopen ? () => void actions.reopen() : null}
          onChanged={onReload}
        />
      </div>
      {banner}
      <SampleBar detail={detail} canCheck={permissions.approve} onChecked={onReload} />
      {detail.note.project ? <AuditLine project={detail.note.project} /> : null}
    </div>
  );
}
