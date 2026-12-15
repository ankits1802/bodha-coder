import { FIX_ORDER } from "@/components/shared/fixOrder";
import type { FixSection, NoteDetail } from "@/lib/api/types";
import { meatRows, type MeatRow } from "./cdiView";
import { refinedPlanOf } from "./refinedPlan";

const SECTION_PREFIX = "to-fix:";

export interface ProviderNotes {
  conditions: MeatRow[];
  plan: string | null;
}

export function fixSectionId(section: FixSection): string {
  return `${SECTION_PREFIX}${section}`;
}

export function sectionsToOpen(section: string | null): string[] {
  if (section === null) return [];
  return section.startsWith(SECTION_PREFIX) ? FIX_ORDER.map(fixSectionId) : [section];
}

export function providerNotes(detail: Pick<NoteDetail, "analysis" | "findings">): ProviderNotes {
  return { conditions: meatRows(detail.findings).filter((row) => row.meat !== null), plan: refinedPlanOf(detail) };
}

export function hasProviderNotes(notes: ProviderNotes): boolean {
  return notes.conditions.length > 0 || notes.plan !== null;
}
