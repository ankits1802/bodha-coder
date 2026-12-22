"use client";

import { useState } from "react";
import { useQueryParams } from "@/hooks/useQueryParams";
import { ASK_OPEN, ASK_PARAM } from "@/lib/paths";
import type { OpenDialog } from "./components/ReviewDialogs";

export interface ReviewDialog {
  open: OpenDialog;
  show: (dialog: OpenDialog) => void;
  close: () => void;
  closeThen: (run: () => void) => () => void;
}

export function useReviewDialog(canAsk: boolean): ReviewDialog {
  const query = useQueryParams();
  const [open, show] = useState<OpenDialog>(() => (canAsk && query.get(ASK_PARAM) === ASK_OPEN ? "ask" : null));

  function close(): void {
    show(null);
    if (query.get(ASK_PARAM) !== null) query.update({ [ASK_PARAM]: null });
  }

  const closeThen = (run: () => void) => () => {
    close();
    run();
  };

  return { open, show, close, closeThen };
}
