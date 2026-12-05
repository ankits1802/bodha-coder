"use client";

import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { useAction } from "@/hooks/useAction";
import { removeProvider } from "@/lib/api/practice";
import type { Provider, RemovalOutcome } from "@/lib/api/types";
import { PROVIDER_TEXT } from "./strings";

interface RemoveProviderDialogProps {
  provider: Provider | null;
  onClose: () => void;
  onRemoved: (provider: Provider, outcome: RemovalOutcome) => void;
}

export function RemoveProviderDialog({ provider, onClose, onRemoved }: RemoveProviderDialogProps) {
  const remove = useAction(removeProvider);
  const words = PROVIDER_TEXT.confirmRemove;

  async function confirm(): Promise<void> {
    if (!provider) return;
    const outcome = await remove.run(provider.id);
    if (outcome.ok) onRemoved(provider, outcome.value.outcome);
  }

  return (
    <ConfirmDialog
      open={provider !== null}
      title={provider ? words.title(provider.name) : ""}
      description={words.description}
      confirmLabel={words.action}
      cancelLabel={words.cancel}
      destructive
      pending={remove.pending}
      error={remove.error}
      onConfirm={() => void confirm()}
      onClose={() => {
        remove.clearError();
        onClose();
      }}
    />
  );
}
