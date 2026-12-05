import type { ReviewSettings } from "@/lib/api/types";
import { SETUP_TEXT } from "./strings";

export type SwitchField = "ask_lower_acceptance" | "ask_raise_approval";
export type PercentField = "sample_percent_correct" | "sample_percent_lower" | "sample_pass_percent";
export type PercentDraft = Pick<ReviewSettings, SwitchField> & Record<PercentField, string>;
type PercentErrors = Partial<Record<PercentField, string>>;

export const SWITCH_FIELDS: readonly SwitchField[] = ["ask_lower_acceptance", "ask_raise_approval"];
export const PERCENT_FIELDS: readonly PercentField[] = ["sample_percent_correct", "sample_percent_lower", "sample_pass_percent"];

const LIMITS: Record<PercentField, readonly [number, number]> = {
  sample_percent_correct: [0, 100],
  sample_percent_lower: [0, 100],
  sample_pass_percent: [50, 100],
};

export function percentDraft(settings: ReviewSettings): PercentDraft {
  return {
    ask_lower_acceptance: settings.ask_lower_acceptance,
    ask_raise_approval: settings.ask_raise_approval,
    sample_percent_correct: String(settings.sample_percent_correct),
    sample_percent_lower: String(settings.sample_percent_lower),
    sample_pass_percent: String(settings.sample_pass_percent),
  };
}

function wholeIn(text: string, [low, high]: readonly [number, number]): number | null {
  const trimmed = text.trim();
  if (!/^\d{1,3}$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value >= low && value <= high ? value : null;
}

export function settingsFrom(draft: PercentDraft): { settings: ReviewSettings | null; errors: PercentErrors } {
  const errors: PercentErrors = {};
  const values = {} as Record<PercentField, number>;
  for (const field of PERCENT_FIELDS) {
    const value = wholeIn(draft[field], LIMITS[field]);
    if (value === null) errors[field] = SETUP_TEXT.review.range(LIMITS[field][0], LIMITS[field][1]);
    else values[field] = value;
  }
  if (Object.keys(errors).length > 0) return { settings: null, errors };
  return { settings: { ask_lower_acceptance: draft.ask_lower_acceptance, ask_raise_approval: draft.ask_raise_approval, ...values }, errors };
}
