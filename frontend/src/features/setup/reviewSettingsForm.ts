import type { CoderOption, ReviewSettings } from "@/lib/api/types";
import { activeChosen } from "./coderChoice";
import { SETUP_TEXT } from "./strings";

export type SwitchField = "ask_lower_acceptance" | "ask_raise_approval" | "count_multiple_morbidities";
export type SampleField = "sample_percent_correct" | "sample_percent_lower";
export type PercentField = SampleField | "sample_pass_percent";
export type SampleChoice = (typeof SAMPLE_PRESETS)[number] | "other";
type AssignField = "auto_assign" | "auto_assign_coders";
export type PercentDraft = Pick<ReviewSettings, SwitchField | AssignField> & Record<PercentField, string> & { other: Record<SampleField, boolean> };
type PercentErrors = Partial<Record<PercentField, string>>;

export const SWITCH_FIELDS: readonly SwitchField[] = ["ask_lower_acceptance", "ask_raise_approval", "count_multiple_morbidities"];
export const SAMPLE_FIELDS: readonly SampleField[] = ["sample_percent_correct", "sample_percent_lower"];
export const PERCENT_FIELDS: readonly PercentField[] = [...SAMPLE_FIELDS, "sample_pass_percent"];
export const SAMPLE_PRESETS = ["2", "5", "10"] as const;

const LIMITS: Record<PercentField, readonly [number, number]> = {
  sample_percent_correct: [0, 100],
  sample_percent_lower: [0, 100],
  sample_pass_percent: [50, 100],
};

function isPreset(text: string): text is (typeof SAMPLE_PRESETS)[number] {
  return (SAMPLE_PRESETS as readonly string[]).includes(text);
}

export function percentDraft(settings: ReviewSettings, coders?: readonly CoderOption[]): PercentDraft {
  const correct = String(settings.sample_percent_correct);
  const lower = String(settings.sample_percent_lower);
  return {
    ask_lower_acceptance: settings.ask_lower_acceptance,
    ask_raise_approval: settings.ask_raise_approval,
    count_multiple_morbidities: settings.count_multiple_morbidities,
    auto_assign: settings.auto_assign,
    auto_assign_coders: coders ? activeChosen(settings.auto_assign_coders, coders) : [...settings.auto_assign_coders].sort(),
    sample_percent_correct: correct,
    sample_percent_lower: lower,
    sample_pass_percent: String(settings.sample_pass_percent),
    other: { sample_percent_correct: !isPreset(correct), sample_percent_lower: !isPreset(lower) },
  };
}

export function sampleChoice(draft: PercentDraft, field: SampleField): SampleChoice {
  const text = draft[field].trim();
  return draft.other[field] || !isPreset(text) ? "other" : text;
}

export function chooseSample(draft: PercentDraft, field: SampleField, choice: SampleChoice): PercentDraft {
  const other = { ...draft.other, [field]: choice === "other" };
  return choice === "other" ? { ...draft, other } : { ...draft, [field]: choice, other };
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
  const switches = Object.fromEntries(SWITCH_FIELDS.map((field) => [field, draft[field]])) as Pick<ReviewSettings, SwitchField>;
  const assigning = { auto_assign: draft.auto_assign, auto_assign_coders: [...draft.auto_assign_coders].sort() };
  return { settings: { ...switches, ...assigning, ...values }, errors };
}
