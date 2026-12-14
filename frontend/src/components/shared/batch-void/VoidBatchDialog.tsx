"use client";

import { useId, useState } from "react";
import { batchCounts } from "@/components/shared/batchProgress";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { RadioOption } from "@/components/ui/RadioOption";
import { useAction } from "@/hooks/useAction";
import type { BatchProgress, BatchVoidReason, VoidedBatch } from "@/lib/api/types";
import { voidBatch } from "@/lib/api/uploads";
import { BATCH_VOID_TEXT } from "./strings";

const words = BATCH_VOID_TEXT;
const REASONS: readonly BatchVoidReason[] = ["uploaded_by_mistake", "wrong_provider_or_date", "uploaded_twice"];

export interface VoidableBatch {
  id: string;
  title: string;
  facts: string;
  counts: BatchProgress["counts"];
}

function SettledNotes({ approved, exported }: { approved: number; exported: number }) {
  if (approved === 0 && exported === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      {exported > 0 ? <InlineAlert tone="warn">{words.exported(exported)}</InlineAlert> : null}
      {approved > 0 ? <InlineAlert tone="warn">{words.approved(approved)}</InlineAlert> : null}
    </div>
  );
}

interface VoidBatchDialogProps {
  batch: VoidableBatch;
  onClose: () => void;
  onVoided: (outcome: VoidedBatch) => void;
}

export function VoidBatchDialog({ batch, onClose, onVoided }: VoidBatchDialogProps) {
  const name = useId();
  const [reason, setReason] = useState<BatchVoidReason>("uploaded_by_mistake");
  const action = useAction(voidBatch);
  const exported = batch.counts.exported ?? 0;
  const voidable = batchCounts(batch).total - exported;

  async function submit(): Promise<void> {
    const outcome = await action.run(batch.id, reason);
    if (outcome.ok) onVoided(outcome.value);
  }

  const footer = (
    <>
      <Button onClick={onClose}>{words.cancel}</Button>
      <Button variant="danger" pending={action.pending} disabled={voidable === 0} onClick={() => void submit()}>
        {words.submit(voidable)}
      </Button>
    </>
  );

  return (
    <Dialog open onClose={onClose} title={batch.title} description={batch.facts} footer={footer}>
      <SettledNotes approved={batch.counts.approved ?? 0} exported={exported} />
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
