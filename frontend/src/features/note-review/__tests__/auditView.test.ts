import { describe, expect, it } from "vitest";
import type { NoteDocumentation } from "@/lib/api/types";
import { auditScore, codingLines, documentationFlag, flaggedLines, passing, requiredLines } from "../auditView";
import { AUDIT, DOCUMENTATION, FULL, NO_SYSTEM, TWELVE } from "./auditFixtures";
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
    expect(documentationFlag("Physical examination", DOCUMENTATION)).toBe("Exam: 2 systems · cardiovascular is vitals only");
    expect(documentationFlag("physical exam", DOCUMENTATION)).toBe("Exam: 2 systems · cardiovascular is vitals only");
    expect(documentationFlag("Chief complaint", DOCUMENTATION)).toBeNull();
  });

  it("says nothing of a fuller review of systems, counts one system in the singular and notes nothing without the reading", () => {
    const single: NoteDocumentation = { ros: { systems: ["respiratory"], count: 1, minimal: true }, exam: { systems: ["skin"], count: 1, vitals_only: [], minimal: true } };
    expect(documentationFlag("Review of systems", FULL)).toBeNull();
    expect(documentationFlag("Review of systems", single)).toBe("ROS minimal · 1 system");
    expect(documentationFlag("Physical examination", single)).toBe("Exam: 1 system");
    expect(documentationFlag("Review of systems", { ros: null, exam: null })).toBeNull();
    expect(documentationFlag("Physical examination", { ros: null, exam: null })).toBeNull();
    expect(documentationFlag("Review of systems", null)).toBeNull();
  });

  it("says nothing of a twelve-system exam or of an exam that names no system, and keeps a vitals-only note on its own", () => {
    const wide: NoteDocumentation = { ros: null, exam: { systems: TWELVE.slice(0, 6), count: 6, vitals_only: ["cardiovascular"], minimal: false } };
    expect(documentationFlag("Physical examination", FULL)).toBeNull();
    expect(documentationFlag("Physical examination", NO_SYSTEM)).toBeNull();
    expect(documentationFlag("Physical examination", wide)).toBe("cardiovascular is vitals only");
  });

  it("keeps each flagged line's state, so the count of required elements does not change", () => {
    const lines = flaggedLines(requiredLines(AUDIT as never), DOCUMENTATION);
    expect(lines.map((line) => [line.state, line.flag])).toEqual([
      ["pass", null],
      ["pass", null],
      ["fail", null],
      ["pass", "ROS minimal · 0 systems"],
      ["pass", "Exam: 2 systems · cardiovascular is vitals only"],
    ]);
    expect(passing(lines)).toBe(4);
  });
});
