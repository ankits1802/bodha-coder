"use client";

import { useEffect, useState } from "react";
import type { ReviewTab } from "./reviewView";
import { revealOnceOpen } from "./useFindingFocus";

export interface RevealTarget {
  key: string;
  tab: ReviewTab;
  section: string | null;
}

export function useReveal(tab: ReviewTab, openSection: (section: string) => void): (target: RevealTarget) => void {
  const [target, setTarget] = useState<RevealTarget | null>(null);

  useEffect(() => {
    if (target === null || target.tab !== tab) return;
    const frame = window.requestAnimationFrame(() => {
      setTarget(null);
      revealOnceOpen(target.key);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [target, tab]);

  return (next) => {
    if (next.section !== null) openSection(next.section);
    setTarget(next);
  };
}
