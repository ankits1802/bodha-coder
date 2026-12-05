"use client";

import { useMemo, useState } from "react";
import { useQueryParams } from "@/hooks/useQueryParams";
import type { NoteDetail } from "@/lib/api/types";
import { reviewGroups, shownEntries, type ShownEntry } from "./reviewList";
import { reviewView } from "./reviewView";
import { revealFinding } from "./useFindingFocus";

export interface NoteEntries {
  shown: Map<string, ShownEntry>;
  supportedOpen: boolean;
  setSupportedOpen: (open: boolean) => void;
  show: (entry: ShownEntry) => void;
}

export function useNoteEntries(detail: NoteDetail): NoteEntries {
  const query = useQueryParams();
  const [supportedOpen, setSupportedOpen] = useState(false);
  const filter = reviewView({ filter: query.get("filter"), tab: query.get("tab"), history: query.get("history") }).filter;
  const shown = useMemo(() => shownEntries(reviewGroups(detail), filter), [detail, filter]);
  return {
    shown,
    supportedOpen,
    setSupportedOpen,
    show: (entry) => {
      if (entry.supported) setSupportedOpen(true);
      window.requestAnimationFrame(() => revealFinding(entry.row));
    },
  };
}
