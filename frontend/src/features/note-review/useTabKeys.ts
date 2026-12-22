"use client";

import { useShortcuts } from "@/components/shared/shortcuts/useShortcuts";
import type { ReviewTab } from "./reviewView";

export function useTabKeys(tabs: readonly ReviewTab[], onTab: (tab: ReviewTab) => void): void {
  const opens = (tab: ReviewTab | undefined) => (tab ? () => onTab(tab) : undefined);
  useShortcuts("review", { firstTab: opens(tabs[0]), secondTab: opens(tabs[1]), thirdTab: opens(tabs[2]), fourthTab: opens(tabs[3]) });
}
