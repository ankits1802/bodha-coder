"use client";

import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { useAction } from "@/hooks/useAction";
import { removeSource } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { SPLIT_TEXT } from "./strings";

const words = SPLIT_TEXT.view;

interface RemoveFileDialogProps {
  source: SourceDetail;
  open: boolean;
  onRemoved: () => void;
  onClose: () => void;
}

export function RemoveFileDialog({ source, open, onRemoved, onClose }: RemoveFileDialogProps) {
  const remove = useAction(() => removeSource(source.id));

  async function discard(): Promise<void> {
    if ((await remove.run()).ok) onRemoved();
  }

  function close(): void {
    remove.clearError();
    onClose();
  }

  return (
    <ConfirmDialog
      open={open}
      title={words.removeTitle}
      description={words.removing(source.file_name)}
      confirmLabel={words.remove}
      cancelLabel={words.cancel}
      pending={remove.pending}
      error={remove.error}
      destructive
      onConfirm={() => void discard()}
      onClose={close}
    />
  );
}
