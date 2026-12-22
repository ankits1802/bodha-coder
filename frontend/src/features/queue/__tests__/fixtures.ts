import type { QueueBatch, QueueFolder, QueuePage, QueueRow, User } from "@/lib/api/types";
import { COMPLETE_TIER } from "@/lib/api/__tests__/serviceTier";

export const CODER: User = {
  id: "user-1",
  name: "Priya Nair",
  email: "priya.nair@example.com",
  role: "coder",
  billing_only: false,
  practice: {
    id: "practice-1",
    name: "Lakeside Primary Care",
    checks: { em: true, icd: true, cdi: true, audit: true, mips: false, hcc: false },
    ...COMPLETE_TIER,
    can_send_texts: true,
    idle_minutes: 15,
    time_zone: "America/Chicago",
    ask_lower_acceptance: true,
    ask_raise_approval: false,
  },
  practices: [{ id: "practice-1", name: "Lakeside Primary Care", role: "coder" }],
};

const LANES: QueuePage["lanes"] = {
  approve: { total: 3, due_soon: 1 },
  coder: { total: 4, due_soon: 2 },
  provider: { total: 1, due_soon: 0 },
  compliance: { total: 2, due_soon: 0 },
};

export const PROVIDER_REASONS: QueuePage["provider_reasons"] = {
  questions: { total: 1, due_soon: 0 },
  waiting_on_provider: { total: 0, due_soon: 0 },
};

export const ROW: QueueRow = {
  id: "note-1",
  patient_name: "Marisol Reyes",
  provider_name: "Elena Varga",
  service_date: "2026-11-25",
  status: "ready",
  lane: "coder",
  lane_reason: "code_changes",
  level_group: "billed_higher",
  headline: "Billed too high",
  place_code: "11",
  visit_type: "Established patient",
  flag_reason: null,
  flagged_by: null,
  analysis_id: "analysis-1",
  due_at: "2026-11-27T18:00:00Z",
  file_name: "2026-11-25 - REYES MARISOL - 99215.pdf",
  assigned_to: null,
  payer: null,
  assignee_name: null,
  billed: ["99215", "I10"],
  suggested: ["99214"],
  em_action: "lower",
  visit_code: "99214",
  impact_cents: -4_211,
  batch_id: "run-1",
  failure: null,
};

export const BATCH: QueueBatch = {
  id: "run-1",
  name: "Priya's batch · 25 Nov",
  uploaded_by_name: "Priya Nair",
  uploaded_on: "2026-11-25",
  total: 10,
  ready: 8,
  reading: 1,
  failed: 1,
  next_note_id: "note-1",
  renamable: true,
  counts: { ready: 8, queued: 1, failed: 1 },
};

export const READING_BATCH: QueueBatch = {
  ...BATCH,
  id: "run-3",
  name: "Adam's batch · 26 Nov",
  uploaded_by_name: "Adam Ortiz",
  total: 2,
  ready: 0,
  reading: 2,
  failed: 0,
  next_note_id: null,
  renamable: false,
  counts: { queued: 2 },
};

export const EARLIER_NOTES: QueueBatch = { ...BATCH, id: "earlier", name: "Earlier notes", uploaded_by_name: null, uploaded_on: null, renamable: false, counts: {} };

export function batchToggleName(name: string): (accessibleName: string) => boolean {
  return (accessibleName) => accessibleName.startsWith(name);
}

export const NOVEMBER: QueueFolder = { id: "2026-11", start: "2026-11-01", end: "2026-11-30", total: 10, ready: 8, reading: 1, failed: 1, next_note_id: "note-1" };

export const NEW_YEAR_WEEK: QueueFolder = { id: "2026-12-28", start: "2026-12-28", end: "2027-01-03", total: 4, ready: 4, reading: 0, failed: 0, next_note_id: "note-7" };

export const LATE_NOVEMBER: QueueFolder = { id: "2026-11-23", start: "2026-11-23", end: "2026-11-29", total: 6, ready: 0, reading: 6, failed: 0, next_note_id: null };

export const OCTOBER: QueueFolder = { id: "2026-10", start: "2026-10-01", end: "2026-10-31", total: 3, ready: 0, reading: 3, failed: 0, next_note_id: null };

export const GROUPS = { level_correct: { total: 0, due_soon: 0 }, billed_lower: { total: 0, due_soon: 0 }, billed_higher: { total: 1, due_soon: 0 } };

export function page(items: QueueRow[], failed = 0): QueuePage {
  return { items, lanes: LANES, provider_reasons: PROVIDER_REASONS, groups: GROUPS, total: 10, all_total: 12, failed, page_size: 50, project: null };
}
