"use client";

import { VoidBatchDialog } from "@/components/shared/batch-void/VoidBatchDialog";
import type { QueueBatch, VoidedBatch } from "@/lib/api/types";
import { voidableBatch } from "../queueBatches";
import { RenameBatchDialog } from "./RenameBatchDialog";

export type BatchDialogState = { kind: "rename" | "void"; batch: QueueBatch } | null;

interface BatchDialogsProps {
  dialog: BatchDialogState;
  onClose: () => void;
  onRenamed: () => void;
  onVoided: (outcome: VoidedBatch) => void;
}

export function BatchDialogs({ dialog, onClose, onRenamed, onVoided }: BatchDialogsProps) {
  if (dialog === null) return null;
  if (dialog.kind === "rename") return <RenameBatchDialog batch={dialog.batch} onClose={onClose} onRenamed={onRenamed} />;
  return <VoidBatchDialog batch={voidableBatch(dialog.batch)} onClose={onClose} onVoided={onVoided} />;
}
