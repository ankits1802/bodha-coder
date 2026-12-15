"use client";

import { useState } from "react";
import { batchCounts } from "@/components/shared/batchProgress";
import { BatchVoidOutcome } from "@/components/shared/batch-void/BatchVoidOutcome";
import { VoidBatchDialog } from "@/components/shared/batch-void/VoidBatchDialog";
import { SHARED_TEXT } from "@/components/shared/strings";
import { Pager, offsetFrom } from "@/components/ui/Pager";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { usePlaceNames } from "@/hooks/usePlaceNames";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote } from "@/hooks/useRemote";
import { useWhileReading } from "@/hooks/useWhileReading";
import type { UploadedBatch, VoidedBatch } from "@/lib/api/types";
import { getUploadHistory } from "@/lib/api/uploads";
import { canDo, canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { UPLOAD_TEXT } from "../strings";
import { voidableUpload } from "../uploadHistory";
import { UploadHistoryTable } from "./UploadHistoryTable";

const words = UPLOAD_TEXT.history;
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };

export function RecentUploads({ refresh }: { refresh: number }) {
  const { user } = useSession();
  const query = useQueryParams();
  const offset = offsetFrom(query.get("offset"));
  const history = useRemote(`upload-history:${offset}:${refresh}`, () => getUploadHistory(offset));
  const placeNames = usePlaceNames();
  const [voiding, setVoiding] = useState<UploadedBatch | null>(null);
  const [outcome, setOutcome] = useState<VoidedBatch | null>(null);
  const page = history.state.status === "success" ? history.state.data : null;
  useWhileReading(page?.items.some((batch) => batchCounts(batch).pending > 0) ?? false, history.reload);
  const pager = page ? (
    <Pager
      offset={page.offset}
      pageSize={page.page_size}
      shown={page.items.length}
      total={page.total}
      text={SHARED_TEXT.pager}
      onOffset={(next) => query.update({ offset: next > 0 ? String(next) : null })}
    />
  ) : null;

  function voided(result: VoidedBatch): void {
    setVoiding(null);
    setOutcome(result);
    history.reload();
  }

  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={pager} />
      {outcome ? <BatchVoidOutcome outcome={outcome} /> : null}
      <RemoteView
        state={history.state}
        text={REMOTE_TEXT}
        isEmpty={(data) => data.items.length === 0 && data.offset === 0}
        onRetry={history.reload}
      >
        {(data) => (
          <UploadHistoryTable
            batches={data.items}
            placeNames={placeNames}
            linked={canReach(user, "queue")}
            onVoid={canDo(user?.role, "voidBatch") ? setVoiding : undefined}
          />
        )}
      </RemoteView>
      {voiding ? <VoidBatchDialog batch={voidableUpload(voiding, user?.practice?.time_zone)} onClose={() => setVoiding(null)} onVoided={voided} /> : null}
    </Panel>
  );
}
