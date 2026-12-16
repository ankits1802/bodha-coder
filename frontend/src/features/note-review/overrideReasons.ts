import { emptyReason, toReasonChoice, type ReasonDraft } from "@/components/shared/reason-picker/reasonDraft";
import type { Choice, Finding, OverrideChoice, OverrideReason } from "@/lib/api/types";

export const OVERRIDE_REASONS: readonly OverrideReason[] = [
  "documentation",
  "payer_policy",
  "provider_answer",
  "coding_guideline",
  "clinical_context",
  "other",
];

export type OverrideDraft = ReasonDraft<OverrideReason>;

export const EMPTY_OVERRIDE: OverrideDraft = emptyReason<OverrideReason>();

export function toOverride(draft: OverrideDraft): OverrideChoice | null {
  return toReasonChoice(draft);
}

export function departsWith(finding: Finding, choice: Choice): boolean {
  return finding.departing_choices.includes(choice);
}
