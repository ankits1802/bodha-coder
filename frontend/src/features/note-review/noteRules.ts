import type { NoteRule, NoteRuleStatus } from "@/lib/api/types";
import { prefersReducedMotion } from "@/lib/media";

export const RULES_SECTION = "note-rules";

const ORDER: Record<NoteRuleStatus, number> = { flagged: 0, not_checked: 1, met: 2, not_applicable: 3 };

export function orderedRules(rules: readonly NoteRule[]): NoteRule[] {
  return rules.map((rule, index) => ({ rule, index })).sort((a, b) => ORDER[a.rule.status] - ORDER[b.rule.status] || a.index - b.index).map(({ rule }) => rule);
}

export function flaggedRules(rules: readonly NoteRule[]): NoteRule[] {
  return rules.filter((rule) => rule.status === "flagged");
}

export function revealRules(): void {
  const section = document.getElementById(RULES_SECTION);
  if (!section) return;
  section.scrollIntoView({ block: "start", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  section.focus({ preventScroll: true });
}
