import type { RepeatVisits, RepeatVisitsInput } from "@/lib/api/types";
import { SETUP_TEXT } from "./strings";

const ERRORS = SETUP_TEXT.repeatVisits.errors;

export const MAX_WINDOWS = 5;
export const VISITS_RANGE = { min: 2, max: 50 } as const;
export const DAYS_RANGE = { min: 1, max: 365 } as const;
const MAX_SPECIALTIES = 20;
const SPECIALTY_LENGTH = 80;
const LINE_BREAK = /\r?\n/;

export type WindowField = "visits" | "days";
export type WindowErrors = Partial<Record<WindowField, string>>;

interface Range {
  min: number;
  max: number;
}

export interface WindowDraft {
  id: number;
  visits: string;
  days: string;
}

export interface RepeatDraft {
  windows: WindowDraft[];
  specialties: string;
  facilityRounds: boolean;
}

export function draftFrom(settings: RepeatVisits): RepeatDraft {
  return {
    windows: settings.windows.map((window, index) => ({ id: index, visits: String(window.visits), days: String(window.days) })),
    specialties: settings.skip_specialties.join("\n"),
    facilityRounds: settings.include_facility_rounds,
  };
}

export function withNewWindow(windows: readonly WindowDraft[]): WindowDraft[] {
  const id = windows.reduce((highest, row) => Math.max(highest, row.id), -1) + 1;
  return [...windows, { id, visits: "", days: "" }];
}

function wholeNumber(text: string, range: Range): number | null {
  const trimmed = text.trim();
  const value = Number(trimmed);
  return trimmed !== "" && Number.isInteger(value) && value >= range.min && value <= range.max ? value : null;
}

export function windowErrors(windows: readonly WindowDraft[]): Map<number, WindowErrors> {
  const errors = new Map<number, WindowErrors>();
  const seen = new Set<number>();
  for (const row of windows) {
    const found: WindowErrors = {};
    if (wholeNumber(row.visits, VISITS_RANGE) === null) found.visits = ERRORS.visits;
    const days = wholeNumber(row.days, DAYS_RANGE);
    if (days === null) found.days = ERRORS.days;
    else if (seen.has(days)) found.days = ERRORS.sameDays;
    else seen.add(days);
    if (found.visits || found.days) errors.set(row.id, found);
  }
  return errors;
}

export function specialtyList(text: string): string[] {
  return text
    .split(LINE_BREAK)
    .map((name) => name.trim())
    .filter((name) => name !== "");
}

export function specialtyError(text: string): string | null {
  const names = specialtyList(text);
  if (names.length > MAX_SPECIALTIES) return ERRORS.manySpecialties;
  if (names.some((name) => name.length > SPECIALTY_LENGTH)) return ERRORS.longSpecialty;
  const distinct = new Set(names.map((name) => name.toLocaleLowerCase()));
  return distinct.size === names.length ? null : ERRORS.repeatedSpecialty;
}

export function settingsFrom(draft: RepeatDraft): RepeatVisitsInput | null {
  if (windowErrors(draft.windows).size > 0 || specialtyError(draft.specialties) !== null) return null;
  return {
    windows: draft.windows.map((row) => ({ visits: Number(row.visits.trim()), days: Number(row.days.trim()) })),
    skip_specialties: specialtyList(draft.specialties),
    include_facility_rounds: draft.facilityRounds,
  };
}

function draftKey(draft: RepeatDraft): string {
  return JSON.stringify([draft.windows.map((row) => [row.visits.trim(), row.days.trim()]), specialtyList(draft.specialties), draft.facilityRounds]);
}

export function isChanged(draft: RepeatDraft, stored: RepeatVisits): boolean {
  return draftKey(draft) !== draftKey(draftFrom(stored));
}
