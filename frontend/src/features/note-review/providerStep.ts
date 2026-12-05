import type { NoteDetail, PracticeSummary } from "@/lib/api/types";
import { REVIEW_TEXT } from "./strings";

type StepSettings = Pick<PracticeSummary, "ask_lower_acceptance" | "ask_raise_approval">;

export function providerStepLine(detail: Pick<NoteDetail, "note" | "findings">, practice: StepSettings | null): string | null {
  if (!practice || detail.note.status !== "ready") return null;
  const visit = detail.findings.find((finding) => finding.kind === "em");
  if (!visit?.code_after) return null;
  const group = detail.note.level_group;
  if (group === "billed_higher" && practice.ask_lower_acceptance && visit.choice === "accept") {
    return REVIEW_TEXT.providerStep.lower(visit.code_after);
  }
  if (group === "billed_lower" && practice.ask_raise_approval && visit.choice === "accept") {
    return REVIEW_TEXT.providerStep.raise(visit.code_after);
  }
  return null;
}
