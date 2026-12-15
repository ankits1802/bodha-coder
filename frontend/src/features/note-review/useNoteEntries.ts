"use client";

import { useMemo } from "react";
import type { NoteDetail } from "@/lib/api/types";
import { sectionsToOpen } from "./fixSections";
import type { OpenSections } from "./openSections";
import { reviewGroups } from "./reviewList";
import { tabEntries, type ShownEntry } from "./reviewTabs";
import type { ReviewTab } from "./reviewView";
import { revealOnceOpen } from "./useFindingFocus";

export interface NoteEntries {
  shown: Map<string, ShownEntry>;
  show: (entry: ShownEntry) => void;
  reach: (key: string) => void;
  open: (section: string) => void;
}

export function useNoteEntries(detail: NoteDetail, tab: ReviewTab, sections: OpenSections): NoteEntries {
  const shown = useMemo(() => tabEntries(detail, reviewGroups(detail), tab), [detail, tab]);

  function reach(key: string): void {
    const section = shown.get(key)?.section;
    if (section) sections.setOpen(section, true);
  }

  return {
    shown,
    reach,
    open: (section) => sections.setOpen(section, true),
    show: (entry) => {
      for (const section of sectionsToOpen(entry.section)) sections.setOpen(section, true);
      window.requestAnimationFrame(() => revealOnceOpen(entry.row));
    },
  };
}
