import { CODER } from "@/features/queue/__tests__/fixtures";
import type { AuditNote, AuditProject, User } from "@/lib/api/types";

export const COMPLIANCE_USER: User = { ...CODER, role: "compliance" };

export const PROJECT: AuditProject = {
  id: "project-1",
  name: "Two-year chart review",
  provider_id: "provider-1",
  provider_name: "Rena Ortiz",
  starts_on: "2025-01-01",
  ends_on: "2026-11-30",
  billed_codes: null,
  status: "open",
  state: "reading",
  created_at: "2026-12-01T09:00:00Z",
  figures: {
    total: 9840,
    read: 5912,
    failed: 0,
    unread: 3928,
    audited: 1200,
    level_correct: 4198,
    billed_higher: 1140,
    billed_lower: 212,
    revert: 46310,
    unpriced: 0,
    compared: 0,
    agreed: 0,
  },
};

export const NOTE: AuditNote = {
  id: "note-1",
  service_date: "2025-10-14",
  patient_name: "Marion Hale",
  file_name: "2025-10-14 - HALE MARION - 99310.pdf",
  status: "ready",
  level_group: "billed_higher",
  outcome: "billed_higher",
  billed: "99310",
  bodha: "99309",
  audited: false,
  audited_level: null,
  coder: null,
  difference: -41.8,
  why: {
    reasoning: "Billed 99310; the note supports 99309 because risk is moderate.",
    mdm_level: "Moderate",
    basis: "MDM",
    time_minutes: null,
    levels: [
      { element: "problems", needed: "High", shown: "Moderate", met: false, component: "absent" },
      { element: "risk", needed: "High", shown: "High", met: true, component: "present" },
    ],
    recommendation: "Document the management options considered.",
    checklist: [
      { table: "Table A", item: "Severe Exacerbation / Life threatening / Multiple morbidities", mark: "not_mentioned" },
      { table: "Table C", item: "Prescription drug management", mark: "yes" },
    ],
  },
};
