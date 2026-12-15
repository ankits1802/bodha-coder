"use client";

import { useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { BatchVoidOutcome } from "@/components/shared/batch-void/BatchVoidOutcome";
import { SignatureGateDialog } from "@/components/shared/signature/SignatureDialog";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRememberedParams } from "@/hooks/useRememberedParams";
import { useUsageTask } from "@/hooks/useUsageTask";
import type { QueueBatch, User, VoidedBatch } from "@/lib/api/types";
import { canDo, canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import type { BatchHeaderActions } from "./components/BatchHeader";
import { BatchDialogs, type BatchDialogState } from "./components/BatchDialogs";
import { BulkActions, type BulkDialog } from "./components/BulkActions";
import { Pager } from "./components/Pager";
import { QueueBatchList } from "./components/QueueBatchList";
import { QueueFiltersBar } from "./components/QueueFiltersBar";
import { QueueHeaderActions } from "./components/QueueHeaderActions";
import { QueueTable } from "./components/QueueTable";
import { QueueViewsBar } from "./components/QueueViewsBar";
import { RoundPanel } from "./components/RoundPanel";
import { noteTotal } from "./queueBatches";
import { isApprovable, noteHref } from "./queueRules";
import { rowControls } from "./rowControls";
import { QUEUE_TEXT } from "./strings";
import { useQueueActions } from "./useQueueActions";
import { useQueueBatches } from "./useQueueBatches";
import { useQueueFilters } from "./useQueueFilters";
import { useQueueSelection } from "./useQueueSelection";
import { useQueueShortcuts } from "./useQueueShortcuts";

const REMOTE_TEXT = { loading: QUEUE_TEXT.loading, empty: QUEUE_TEXT.empty, retry: QUEUE_TEXT.retry };
const REMEMBERED = ["lane", "reason", "assigned", "provider_id", "sort"] as const;

function QueueContent({ user }: { user: User }) {
  const filters = useQueueFilters();
  const scoped = filters.projectId !== "";
  useRememberedParams(scoped ? "audit-queue" : "queue", REMEMBERED);
  useUsageTask("queue");
  const batches = useQueueBatches(filters);
  const selection = useQueueSelection(filters.key);
  const [dialog, setDialog] = useState<BulkDialog>(null);
  const [batchDialog, setBatchDialog] = useState<BatchDialogState>(null);
  const [voided, setVoided] = useState<VoidedBatch | null>(null);
  const actions = useQueueActions(() => {
    selection.select([]);
    batches.reload();
  }, filters.projectId);
  const page = batches.page;
  const rows = page?.items ?? [];
  const reviewHref = (noteId: string) => noteHref(noteId, filters.lane, filters.reason, filters.projectId);
  const next = rows.find((row) => row.status === "ready")?.id ?? batches.list.find((batch) => batch.next_note_id)?.next_note_id;
  const nextHref = next ? reviewHref(next) : null;
  const selectedRows = rows.filter((row) => selection.selectedIds.includes(row.id));
  const controls = rowControls(user, filters, actions, selection);
  const openDialog = () => {
    actions.clearDialogErrors();
    setDialog("assign");
  };
  useQueueShortcuts({ user, filters, rows, selection, nextHref, onAssign: openDialog });
  const approvable = page && filters.lane === "approve" && canDo(user.role, "approve") ? rows.filter(isApprovable) : [];
  const listed = batches.state.status === "success" ? batches.list : null;
  const batchActions: BatchHeaderActions = {
    canVoid: canDo(user.role, "voidBatch"),
    reviewHref,
    onToggle: batches.toggle,
    onRename: (batch: QueueBatch) => setBatchDialog({ kind: "rename", batch }),
    onVoid: (batch: QueueBatch) => setBatchDialog({ kind: "void", batch }),
  };
  const header = (
    <QueueHeaderActions
      project={page?.project ?? null}
      failed={page && canDo(user.role, "retry") ? page.failed : 0}
      retrying={actions.retrying}
      onRetry={() => void actions.retryFailed()}
      nextHref={nextHref}
      approvable={approvable.length}
      approving={actions.approving}
      onApprove={() => void actions.approveSelected(approvable.map((row) => row.id))}
    />
  );

  return (
    <>
      <PageHeader title={QUEUE_TEXT.title} subtitle={listed ? QUEUE_TEXT.subtitle(noteTotal(listed), listed.length) : undefined} actions={header} />
      {scoped ? null : <QueueViewsBar filters={filters} />}
      <QueueFiltersBar filters={filters} counts={page} batches={batches.list} />
      {filters.group === "level_correct" || filters.group === "billed_lower" ? (
        <RoundPanel group={filters.group} projectId={filters.projectId} canAct={canDo(user.role, "approve")} onApproved={batches.reload} />
      ) : null}
      {actions.notice ? <InlineAlert tone="ok">{actions.notice}</InlineAlert> : null}
      {actions.error ? <InlineAlert tone="bad">{actions.error}</InlineAlert> : null}
      {voided ? <BatchVoidOutcome outcome={voided} className="" /> : null}
      {batches.missing ? <InlineAlert tone="warn">{QUEUE_TEXT.batches.missing}</InlineAlert> : null}
      <RemoteView
        panel
        state={batches.state}
        text={REMOTE_TEXT}
        isEmpty={(list) => list.length === 0}
        emptyAction={
          !scoped && canReach(user, "upload") ? (
            <ButtonLink href="/upload" variant="primary">
              {QUEUE_TEXT.upload}
            </ButtonLink>
          ) : undefined
        }
        onRetry={batches.reload}
      >
        {(list) => (
          <QueueBatchList batches={list} openId={batches.openId} folded={batches.folded} rows={batches.rows} text={REMOTE_TEXT} actions={batchActions} onRetryRows={batches.reloadRows}>
            {(data) => (
              <>
                <QueueTable rows={data.items} grouped={filters.sort === "due"} selectedIds={selection.selectedIds} controls={controls} onSelectAll={selection.select} />
                <Pager offset={filters.offset} pageSize={data.page_size} shown={data.items.length} onOffset={(offset) => filters.update({ offset: offset ? String(offset) : null })} />
              </>
            )}
          </QueueBatchList>
        )}
      </RemoteView>
      <BulkActions member={user} rows={selectedRows} actions={actions} dialog={dialog} audit={scoped} onDialog={setDialog} onClear={() => selection.select([])} />
      <BatchDialogs
        dialog={batchDialog}
        onClose={() => setBatchDialog(null)}
        onRenamed={() => {
          setBatchDialog(null);
          batches.reload();
        }}
        onVoided={(outcome) => {
          setBatchDialog(null);
          setVoided(outcome);
          batches.reload();
        }}
      />
      <SignatureGateDialog gate={actions.signatureGate} />
    </>
  );
}

export function QueueScreen() {
  const { user } = useSession();
  return <AreaGuard area="queue">{user ? <QueueContent user={user} /> : null}</AreaGuard>;
}
