"use client";

import { useShortcuts, type ShortcutHandlers } from "@/components/shared/shortcuts/useShortcuts";
import type { ReviewPermissions } from "./permissions";
import type { ReviewActions } from "./useReviewActions";

export type ReviewShortcutHandlers = Pick<ShortcutHandlers, "nextNote" | "previousNote" | "approve" | "askProvider">;

export function approveKey(permissions: ReviewPermissions, actions: ReviewActions): (() => void) | undefined {
  if (permissions.compliance) return () => void actions.decideCompliance("confirm", null);
  return permissions.approve ? () => void actions.approve() : undefined;
}

export function useReviewShortcuts(handlers: ReviewShortcutHandlers): void {
  useShortcuts("review", handlers);
}
