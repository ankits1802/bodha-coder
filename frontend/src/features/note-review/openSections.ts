"use client";

import { createContext, useContext, useMemo, useState } from "react";
import type { NoteDetail } from "@/lib/api/types";
import { reviewGroups } from "./reviewList";
import { decisionSections } from "./reviewTabs";

export interface OpenSections {
  isOpen: (id: string, needsDecision: boolean) => boolean;
  setOpen: (id: string, open: boolean) => void;
}

export const SectionsContext = createContext<OpenSections | null>(null);

export function useOpenSections(detail: Pick<NoteDetail, "note" | "findings">): OpenSections {
  const [opened] = useState(() => decisionSections(reviewGroups(detail)));
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  return useMemo(
    () => ({
      isOpen: (id, needsDecision) => chosen[id] ?? (needsDecision || opened.has(id)),
      setOpen: (id, open) => setChosen((current) => (current[id] === open ? current : { ...current, [id]: open })),
    }),
    [chosen, opened],
  );
}

export function useSection(id: string, needsDecision: boolean): [boolean, (open: boolean) => void] {
  const sections = useContext(SectionsContext);
  const [own, setOwn] = useState<boolean | null>(null);
  if (sections) return [sections.isOpen(id, needsDecision), (open) => sections.setOpen(id, open)];
  return [own ?? needsDecision, setOwn];
}
