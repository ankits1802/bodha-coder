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
import { FOLDERS_PARAM } from "@/lib/paths";
import { canDo, canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { BatchDialogs, type BatchDialogState } from "./components/BatchDialogs";
import { BulkActions, type BulkDialog } from "./components/BulkActions";
import { Pager } from "./components/Pager";
import { QueueFiltersBar } from "./components/QueueFiltersBar";
import { QueueHeaderActions } from "./components/QueueHeaderActions";
import { QueueSectionList } from "./components/QueueSectionList";
import type { QueueSectionActions } from "./components/SectionActions";
import { QueueTable } from "./components/QueueTable";
import { QueueViewsBar } from "./components/QueueViewsBar";
import { RoundPanel } from "./components/RoundPanel";
import { noteTotal } from "./queueBatches";
import { isApprovable, nextToReview, noteHref, noteScopeOf } from "./queueRules";
import { rowControls } from "./rowControls";
import { QUEUE_TEXT } from "./strings";
import { useQueueActions } from "./useQueueActions";
import { useQueueFilters } from "./useQueueFilters";
import { useQueueSections } from "./useQueueSections";
import { useQueueSelection } from "./useQueueSelection";
import { useQueueShortcuts } from "./useQueueShortcuts";

const REMOTE_TEXT = { loading: QUEUE_TEXT.loading, empty: QUEUE_TEXT.empty, retry: QUEUE_TEXT.retry };
const REMEMBERED = ["lane", "reason", "assigned", "provider_id", "sort", FOLDERS_PARAM] as const;
const LASTING = [FOLDERS_PARAM] as const;

function QueueContent({ user }: { user: User }) {
  const filters = useQueueFilters();
  const scoped = filters.projectId !== "";
  useRememberedParams(scoped ? "audit-queue" : "queue", REMEMBERED, LASTING);
  useUsageTask("queue");
  const sections = useQueueSections(filters);
  const selection = useQueueSelection(filters.key);
  const [dialog, setDialog] = useState<BulkDialog>(null);
  const [batchDialog, setBatchDialog] = useState<BatchDialogState>(null);
  const [voided, setVoided] = useState<VoidedBatch | null>(null);
  const actions = useQueueActions(() => {
    selection.select([]);
    sections.reload();
  }, filters.projectId);
  const page = sections.page;
  const rows = page?.items ?? [];
  const reviewHref = (noteId: string, section: string | null) => noteHref(noteId, { ...noteScopeOf(filters), section });
  const next = nextToReview(rows, sections.openId, sections.list);
  const nextHref = next ? reviewHref(next.id, next.section) : null;
  const selectedRows = rows.filter((row) => selection.selectedIds.includes(row.id));
  const controls = rowControls(user, actions, selection, (noteId) => reviewHref(noteId, sections.openId));
  const openDialog = () => {
    actions.clearDialogErrors();
    setDialog("assign");
  };
  useQueueShortcuts({ user, filters, rows, selection, nextHref, onAssign: openDialog });
  const approvable = page && filters.lane === "approve" && canDo(user.role, "approve") ? rows.filter(isApprovable) : [];
  const listed = sections.state.status === "success" ? sections.list : null;
  const sectionActions: QueueSectionActions = {
    grouping: filters.grouping,
    canVoid: canDo(user.role, "voidBatch"),
    reviewHref,
    onToggle: sections.toggle,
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
      selecting={selectedRows.length > 0}
    />
  );

  return (
    <>
      <PageHeader title={QUEUE_TEXT.title} subtitle={listed ? QUEUE_TEXT.subtitle[filters.grouping](noteTotal(listed), listed.length) : undefined} actions={header} />
      {scoped ? null : <QueueViewsBar filters={filters} />}
      <QueueFiltersBar filters={filters} counts={page} batches={sections.batches} />
      {filters.group === "level_correct" || filters.group === "billed_lower" ? (
        <RoundPanel group={filters.group} projectId={filters.projectId} canAct={canDo(user.role, "approve")} onApproved={sections.reload} />
      ) : null}
      {actions.notice ? <InlineAlert tone="ok">{actions.notice}</InlineAlert> : null}
      {actions.error ? <InlineAlert tone="bad">{actions.error}</InlineAlert> : null}
      {voided ? <BatchVoidOutcome outcome={voided} className="" /> : null}
      {sections.missing ? <InlineAlert tone="warn">{QUEUE_TEXT.batches.missing}</InlineAlert> : null}
      <RemoteView
        panel
        state={sections.state}
        text={REMOTE_TEXT}
        isEmpty={(list) => list.length === 0}
        emptyAction={
          !scoped && canReach(user, "upload") ? (
            <ButtonLink href="/upload" variant="primary">
              {QUEUE_TEXT.upload}
            </ButtonLink>
          ) : undefined
        }
        onRetry={sections.reload}
      >
        {(list) => (
          <QueueSectionList sections={list} openId={sections.openId} folded={sections.folded} rows={sections.rows} text={REMOTE_TEXT} actions={sectionActions} onRetryRows={sections.reloadRows}>
            {(data) => (
              <>
                <QueueTable rows={data.items} grouped={filters.sort === "due"} selectedIds={selection.selectedIds} controls={controls} onSelectAll={selection.select} />
                <Pager offset={filters.offset} pageSize={data.page_size} shown={data.items.length} onOffset={(offset) => filters.update({ offset: offset ? String(offset) : null })} />
              </>
            )}
          </QueueSectionList>
        )}
      </RemoteView>
      <BulkActions member={user} rows={selectedRows} actions={actions} dialog={dialog} audit={scoped} onDialog={setDialog} onClear={() => selection.select([])} />
      <BatchDialogs
        dialog={batchDialog}
        onClose={() => setBatchDialog(null)}
        onRenamed={() => {
          setBatchDialog(null);
          sections.reload();
        }}
        onVoided={(outcome) => {
          setBatchDialog(null);
          setVoided(outcome);
          sections.reload();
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
