import type { BilledSource, NoteDetail } from "@/lib/api/types";
import { latestBilled } from "./findings";
import { REVIEW_TEXT } from "./strings";

export type MissingVisitCode = "none" | "inNote";

export function sourceCaption(source: BilledSource | null | undefined): string | null {
  return source && source !== "none" ? REVIEW_TEXT.billedSource[source] : null;
}

export function missingVisitCode(detail: Pick<NoteDetail, "note" | "analysis" | "history">): MissingVisitCode | null {
  if (detail.note.billed_source !== "none") return null;
  if (latestBilled(detail.history).some((code) => code.type === "CPT")) return null;
  return detail.analysis?.code_in_note === true ? "inNote" : "none";
}
