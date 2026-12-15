"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { RadioOption } from "@/components/ui/RadioOption";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import { Spinner } from "@/components/ui/Spinner";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import type { BatchRefusal, BatchVoidPreview, BatchVoidReason, VoidedBatch } from "@/lib/api/types";
import { getVoidPreview, voidBatch, type BatchTarget } from "@/lib/api/uploads";
import { BATCH_VOID_TEXT } from "./strings";

const words = BATCH_VOID_TEXT;
const REASONS: readonly BatchVoidReason[] = ["uploaded_by_mistake", "wrong_provider_or_date", "uploaded_twice"];
const KEPT: readonly BatchRefusal[] = ["exported", "reading", "provider_request"];

export interface VoidableBatch {
  target: BatchTarget;
  title: string;
  facts: string;
}

function VoidSummary({ preview }: { preview: BatchVoidPreview }) {
  const kept = KEPT.map((reason) => ({ reason, count: preview.kept[reason] ?? 0 })).filter(({ count }) => count > 0);
  if (kept.length === 0 && preview.approved === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      {kept.map(({ reason, count }) => (
        <InlineAlert key={reason} tone="warn">
          {words.kept[reason](count)}
        </InlineAlert>
      ))}
      {preview.approved > 0 ? <InlineAlert tone="warn">{words.approved(preview.approved)}</InlineAlert> : null}
    </div>
  );
}

function PreviewState({ state, onRetry }: { state: RemoteStatus<BatchVoidPreview>; onRetry: () => void }) {
  if (state.status === "loading") return <Spinner label={words.counting} />;
  if (state.status === "error") {
    const retry = (
      <Button size="sm" onClick={onRetry}>
        {words.retry}
      </Button>
    );
    return (
      <InlineAlert tone="bad" action={retry}>
        {state.error}
      </InlineAlert>
    );
  }
  return <VoidSummary preview={state.data} />;
}

interface VoidBatchDialogProps {
  batch: VoidableBatch;
  onClose: () => void;
  onVoided: (outcome: VoidedBatch) => void;
}

export function VoidBatchDialog({ batch, onClose, onVoided }: VoidBatchDialogProps) {
  const name = useId();
  const [reason, setReason] = useState<BatchVoidReason>("uploaded_by_mistake");
  const preview = useRemote(`void-preview:${batch.target.kind}:${batch.target.id}`, () => getVoidPreview(batch.target));
  const action = useAction(voidBatch);
  const voidable = preview.state.status === "success" ? preview.state.data.voidable : null;

  async function submit(): Promise<void> {
    const outcome = await action.run(batch.target, reason);
    if (outcome.ok) onVoided(outcome.value);
  }

  const footer = (
    <>
      <Button onClick={onClose}>{words.cancel}</Button>
      <Button variant="danger" pending={action.pending} disabled={!voidable} onClick={() => void submit()}>
        {voidable === null ? words.submitUncounted : words.submit(voidable)}
      </Button>
    </>
  );

  return (
    <Dialog open onClose={onClose} title={batch.title} description={batch.facts} footer={footer}>
      <PreviewState state={preview.state} onRetry={preview.reload} />
      <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
        <legend className="mb-2 p-0 text-subhead font-medium text-secondary">{words.reason}</legend>
        {REASONS.map((value) => (
          <RadioOption key={value} name={name} value={value} checked={reason === value} onSelect={() => setReason(value)}>
            {words.reasons[value]}
          </RadioOption>
        ))}
      </fieldset>
      {action.error ? <InlineAlert tone="bad">{action.error}</InlineAlert> : null}
    </Dialog>
  );
}
