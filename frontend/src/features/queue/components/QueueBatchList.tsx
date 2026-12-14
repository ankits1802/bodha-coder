"use client";

import { useId, type ReactNode } from "react";
import { Panel } from "@/components/ui/Panel";
import { RemoteView, type RemoteStatus, type RemoteText } from "@/components/ui/RemoteView";
import type { QueueBatch, QueuePage } from "@/lib/api/types";
import { BatchHeader, type BatchHeaderActions } from "./BatchHeader";

interface QueueBatchListProps {
  batches: QueueBatch[];
  openId: string | null;
  folded: boolean;
  rows: RemoteStatus<QueuePage>;
  text: RemoteText;
  actions: BatchHeaderActions;
  onRetryRows: () => void;
  children: (page: QueuePage) => ReactNode;
}

interface BatchSectionProps {
  batch: QueueBatch;
  open: boolean;
  actions: BatchHeaderActions;
  children: ReactNode;
}

function BatchSection({ batch, open, actions, children }: BatchSectionProps) {
  const bodyId = useId();
  return (
    <div className="border-t border-hairline first:border-t-0">
      <BatchHeader batch={batch} open={open} bodyId={bodyId} actions={actions} />
      {open ? <div id={bodyId}>{children}</div> : null}
    </div>
  );
}

export function QueueBatchList({ batches, openId, folded, rows, text, actions, onRetryRows, children }: QueueBatchListProps) {
  return (
    <Panel as="div">
      {batches.map((batch) => (
        <BatchSection key={batch.id} batch={batch} open={batch.id === openId && !folded} actions={actions}>
          <RemoteView state={rows} text={text} isEmpty={(page) => page.items.length === 0} onRetry={onRetryRows}>
            {children}
          </RemoteView>
        </BatchSection>
      ))}
    </Panel>
  );
}
