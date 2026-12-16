import type { NoteDocumentation } from "@/lib/api/types";

export const AUDIT = {
  auditSummary: "Assessment and plan are thin.",
  overallComplianceScore: 62,
  requiredElements: [
    { element: "Chief complaint", present: true, location: null, deficiency: null },
    { element: "History of present illness", present: true, location: null, deficiency: "Limited" },
    { element: "Plan for each problem", present: false, location: null, deficiency: "Missing for hypertension" },
    { element: "Review of systems", present: true, location: null, deficiency: null },
    { element: "Physical examination", present: true, location: null, deficiency: null },
  ],
  codingCompliance: [
    { check: "Code support", status: "Pass", finding: "" },
    { check: "Specificity", status: "Warning", finding: "E78.5 is unspecified" },
  ],
  cmsCDICompliance: [{ standard: "Date", compliant: true, note: "" }],
};
export const DOCUMENTATION: NoteDocumentation = {
  ros: { systems: [], count: 0, minimal: true, by_system: false },
  exam: { systems: ["constitutional", "cardiovascular"], count: 2, vitals_only: false, minimal: true, by_system: true },
};
export const TWELVE = ["constitutional", "eyes", "ent", "neck", "cardiovascular", "respiratory", "gastrointestinal", "genitourinary", "musculoskeletal", "skin", "neurological", "psychiatric"];
export const FULL: NoteDocumentation = {
  ros: { systems: ["constitutional", "cardiovascular", "respiratory"], count: 3, minimal: false, by_system: true },
  exam: { systems: TWELVE, count: 12, vitals_only: false, minimal: false, by_system: true },
};
export const NO_SYSTEM: NoteDocumentation = { ros: null, exam: { systems: [], count: 0, vitals_only: false, minimal: false, by_system: false } };
export const VITALS: NoteDocumentation = { ros: null, exam: { systems: [], count: 0, vitals_only: true, minimal: false, by_system: false } };
