import type { NoteDetail } from "@/lib/api/types";

export interface PlanPart {
  text: string;
  placeholder: boolean;
}

const PLACEHOLDER = /\[[^[\]\n]+\]/g;

export function refinedPlanOf(detail: Pick<NoteDetail, "analysis">): string | null {
  const text = detail.analysis?.cdi.refinedAssessmentPlan?.trim() ?? "";
  return text === "" ? null : text;
}

export function planParts(text: string): PlanPart[] {
  const parts: PlanPart[] = [];
  let cursor = 0;
  for (const match of text.matchAll(PLACEHOLDER)) {
    const start = match.index;
    if (start > cursor) parts.push({ text: text.slice(cursor, start), placeholder: false });
    parts.push({ text: match[0], placeholder: true });
    cursor = start + match[0].length;
  }
  if (cursor < text.length) parts.push({ text: text.slice(cursor), placeholder: false });
  return parts;
}
