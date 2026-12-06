import type { CopiedPatternDetail, CopiedTextNote, CopiedTextProvider } from "@/lib/api/types";

export const PASSAGE = "Advanced dementia with dependence in all activities of daily living. Continue current care plan.";

export function copiedNote(id: string, patient: string, day: string): CopiedTextNote {
  return {
    id,
    patient_name: patient,
    file_name: "visit.pdf",
    service_date: day,
    status: "ready",
    lane: "coder",
    lane_reason: "code_changes",
    headline: "Billed too high",
  };
}

export function copiedProvider(clusterId: number, drafted: CopiedTextNote[] = []): CopiedTextProvider {
  return {
    provider_id: "p1",
    provider_name: "Elena Varga",
    notes: 8,
    patterns: [
      { cluster_id: clusterId, section: "assessment_plan", notes: 8, patients: 6, first_date: "2026-11-03", last_date: "2026-11-28" },
    ],
    outside_ai_notes: drafted,
  };
}

export function patternDetail(clusterId: number): CopiedPatternDetail {
  return {
    cluster_id: clusterId,
    section: "assessment_plan",
    passage: PASSAGE,
    source_note_id: "note-1",
    approved: false,
    notes: [copiedNote("note-1", "Lena Castellano", "2026-11-03")],
  };
}
