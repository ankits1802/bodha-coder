import { describe, expect, it } from "vitest";
import type { NoteDocumentation } from "@/lib/api/types";
import { auditScore, codingLines, documentationFlag, flaggedLines, passing, requiredLines } from "../auditView";
import { AUDIT, DOCUMENTATION, FULL, NO_SYSTEM, TWELVE, VITALS } from "./auditFixtures";
import { noteDetail } from "./fixtures";

describe("the audit checklist as lines", () => {
  it("ticks each required element that is present and counts them", () => {
    const lines = requiredLines(AUDIT as never);
    expect(lines.map((line) => [line.label, line.state, line.note])).toEqual([
      ["Chief complaint", "pass", null],
      ["History of present illness", "pass", "Limited"],
      ["Plan for each problem", "fail", "Missing for hypertension"],
      ["Review of systems", "pass", null],
      ["Physical examination", "pass", null],
    ]);
    expect(passing(lines)).toBe(4);
    expect(codingLines(AUDIT as never).map((line) => line.state)).toEqual(["pass", "warn"]);
    expect(auditScore(noteDetail([], { analysis: { audit: { overallComplianceScore: 104.2 } } as never }))).toBe(100);
    expect(auditScore(noteDetail([]))).toBeNull();
  });

  it("notes a review of systems of one system or none and an exam of few systems, by element name in any case", () => {
    expect(documentationFlag("Review of systems", DOCUMENTATION)).toBe("ROS minimal · 0 systems");
    expect(documentationFlag("REVIEW OF SYSTEMS (ROS)", DOCUMENTATION)).toBe("ROS minimal · 0 systems");
    expect(documentationFlag("Physical examination", DOCUMENTATION)).toBe("Exam: 2 systems");
    expect(documentationFlag("physical exam", DOCUMENTATION)).toBe("Exam: 2 systems");
    expect(documentationFlag("Chief complaint", DOCUMENTATION)).toBeNull();
  });

  it("says nothing of a fuller review of systems, counts one system in the singular and notes nothing without the reading", () => {
    const single: NoteDocumentation = {
      ros: { systems: ["respiratory"], count: 1, minimal: true, by_system: true },
      exam: { systems: ["skin"], count: 1, vitals_only: false, minimal: true, by_system: true },
    };
    expect(documentationFlag("Review of systems", FULL)).toBeNull();
    expect(documentationFlag("Review of systems", single)).toBe("ROS minimal · 1 system");
    expect(documentationFlag("Physical examination", single)).toBe("Exam: 1 system");
    expect(documentationFlag("Review of systems", { ros: null, exam: null })).toBeNull();
    expect(documentationFlag("Physical examination", { ros: null, exam: null })).toBeNull();
    expect(documentationFlag("Review of systems", null)).toBeNull();
  });

  it("says nothing of a twelve-system exam or of an exam that names no system, and notes an exam of vitals alone", () => {
    expect(documentationFlag("Physical examination", FULL)).toBeNull();
    expect(documentationFlag("Physical examination", NO_SYSTEM)).toBeNull();
    expect(documentationFlag("Physical examination", VITALS)).toBe("Exam is vitals only");
  });

  it("notes a fuller review of systems or exam the model found not written system by system", () => {
    const narrative: NoteDocumentation = {
      ros: { systems: ["constitutional", "cardiovascular", "respiratory"], count: 3, minimal: false, by_system: false },
      exam: { systems: TWELVE.slice(0, 6), count: 6, vitals_only: false, minimal: false, by_system: false },
    };
    expect(documentationFlag("Review of systems", narrative)).toBe("ROS not by system");
    expect(documentationFlag("Physical examination", narrative)).toBe("Exam not by system");
  });

  it("notes nothing of the layout of a review of systems or exam when the model did not say how it was written", () => {
    const unknown: NoteDocumentation = {
      ros: { systems: ["constitutional", "cardiovascular", "respiratory"], count: 3, minimal: false, by_system: null },
      exam: { systems: TWELVE.slice(0, 6), count: 6, vitals_only: null, minimal: false, by_system: null },
    };
    expect(documentationFlag("Review of systems", unknown)).toBeNull();
    expect(documentationFlag("Physical examination", unknown)).toBeNull();
  });

  it("keeps each flagged line's state, so the count of required elements does not change", () => {
    const lines = flaggedLines(requiredLines(AUDIT as never), DOCUMENTATION);
    expect(lines.map((line) => [line.state, line.flag])).toEqual([
      ["pass", null],
      ["pass", null],
      ["fail", null],
      ["pass", "ROS minimal · 0 systems"],
      ["pass", "Exam: 2 systems"],
    ]);
    expect(passing(lines)).toBe(4);
  });
});
