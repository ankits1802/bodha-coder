import type { NoteDetail } from "@/lib/api/types";
import { meatRows, type MeatRow, type MeatState } from "./cdiView";
import { refinedPlanOf } from "./refinedPlan";

export const FIX_SECTIONS = { items: "to-fix:items", notes: "to-fix:notes" } as const;

const WEAK_STATES: readonly MeatState[] = ["not_met", "uncertain"];

export interface ProviderNotes {
  conditions: MeatRow[];
  plan: string | null;
}

export function providerNotes(detail: Pick<NoteDetail, "analysis" | "findings">): ProviderNotes {
  const conditions = meatRows(detail.findings).filter((row) => row.meat !== null && WEAK_STATES.includes(row.state));
  return { conditions, plan: refinedPlanOf(detail) };
}

export function hasProviderNotes(notes: ProviderNotes): boolean {
  return notes.conditions.length > 0 || notes.plan !== null;
}
