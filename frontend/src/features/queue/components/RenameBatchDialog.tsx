"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Input } from "@/components/ui/Input";
import { useAction } from "@/hooks/useAction";
import type { BatchRef, QueueBatch } from "@/lib/api/types";
import { renameBatch } from "@/lib/api/uploads";
import { BATCH_NAME_LIMIT } from "../queueBatches";
import { QUEUE_TEXT } from "../strings";

const FORM_ID = "rename-batch";
const words = QUEUE_TEXT.batches;

interface RenameBatchDialogProps {
  batch: QueueBatch;
  onClose: () => void;
  onRenamed: (renamed: BatchRef) => void;
}

export function RenameBatchDialog({ batch, onClose, onRenamed }: RenameBatchDialogProps) {
  const [name, setName] = useState(batch.name);
  const [checked, setChecked] = useState(false);
  const action = useAction(renameBatch);
  const trimmed = name.trim();
  const problem = trimmed ? null : words.nameEmpty;

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setChecked(true);
    if (problem) return;
    const outcome = await action.run(batch.id, trimmed);
    if (outcome.ok) onRenamed(outcome.value);
  }

  const footer = (
    <>
      <Button onClick={onClose}>{QUEUE_TEXT.cancel}</Button>
      <Button type="submit" form={FORM_ID} variant="primary" pending={action.pending}>
        {words.save}
      </Button>
    </>
  );
  return (
    <Dialog open onClose={onClose} title={words.renameTitle} footer={footer}>
      <form id={FORM_ID} onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
        <Field label={words.name} error={checked ? problem : null}>
          {(control) => (
            <Input
              {...control}
              autoFocus
              maxLength={BATCH_NAME_LIMIT}
              value={name}
              onBlur={() => setChecked(true)}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Field>
        {action.error ? <InlineAlert tone="bad">{action.error}</InlineAlert> : null}
      </form>
    </Dialog>
  );
}
