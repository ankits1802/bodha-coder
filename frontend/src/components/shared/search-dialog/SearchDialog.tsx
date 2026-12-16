"use client";

import type { ReactNode } from "react";
import { closeOverlay, openOverlay, useOpenOverlay } from "@/components/shared/overlays";
import { useShortcuts } from "@/components/shared/shortcuts/useShortcuts";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";

interface SearchDialogProps {
  allowed: boolean;
  title: string;
  closeLabel: string;
  children: ReactNode;
}

export function SearchDialog({ allowed, title, closeLabel, children }: SearchDialogProps) {
  const open = useOpenOverlay() === "search";
  useShortcuts("global", { search: allowed ? () => openOverlay("search") : undefined });
  if (!allowed) return null;

  return (
    <Dialog open={open} onClose={closeOverlay} title={title} size="lg" footer={<Button onClick={closeOverlay}>{closeLabel}</Button>}>
      {children}
    </Dialog>
  );
}
