import type { NewAuditProject } from "@/lib/api/types";
import { parseCodeList } from "@/lib/validation";

export const EVERY_VISIT = "every";
export const OTHER_CODES = "other";
export const FOCUS_CODE = "99310";

export type CodeChoice = typeof EVERY_VISIT | typeof FOCUS_CODE | typeof OTHER_CODES;

export interface ProjectDraft {
  name: string;
  providerId: string;
  codes: CodeChoice;
  otherCodes: string;
  start: string | null;
  end: string | null;
}

export type DraftProblem = "name" | "dates" | "codes";

export function emptyDraft(providerId: string): ProjectDraft {
  return { name: "", providerId, codes: EVERY_VISIT, otherCodes: "", start: null, end: null };
}

export function chosenCodes(draft: ProjectDraft): string[] | null {
  if (draft.codes === EVERY_VISIT) return null;
  if (draft.codes === FOCUS_CODE) return [FOCUS_CODE];
  return [...new Set(parseCodeList(draft.otherCodes).codes)];
}

export function draftProblems(draft: ProjectDraft): DraftProblem[] {
  const problems: DraftProblem[] = [];
  if (!draft.name.trim()) problems.push("name");
  if (!draft.start || !draft.end) problems.push("dates");
  const parsed = parseCodeList(draft.otherCodes);
  if (draft.codes === OTHER_CODES && (parsed.codes.length === 0 || parsed.invalid.length > 0)) problems.push("codes");
  return problems;
}

export function projectBody(draft: ProjectDraft): NewAuditProject | null {
  if (draftProblems(draft).length > 0 || !draft.start || !draft.end) return null;
  return {
    name: draft.name.trim(),
    provider_id: draft.providerId,
    starts_on: draft.start,
    ends_on: draft.end,
    billed_codes: chosenCodes(draft),
  };
}
