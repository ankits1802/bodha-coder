import { describe, expect, it } from "vitest";
import type { AuditFigures } from "@/lib/api/types";
import { agreement, auditNoteHref, levelCorrectShare, outcomeView, patientCount, projectCodes, revertNote, shareOfRead, timeLeft, toRevert } from "../auditFacts";

const FIGURES: AuditFigures = {
  total: 9840,
  read: 5912,
  failed: 0,
  unread: 3928,
  audited: 0,
  level_correct: 4198,
  billed_higher: 1140,
  billed_lower: 212,
  revert: 46310,
  unpriced: 0,
  compared: 310,
  agreed: 273,
};

describe("audit facts", () => {
  it("counts level correct against the notes with a visit level and the outcomes against every note read", () => {
    expect(levelCorrectShare(FIGURES)).toBeCloseTo(4198 / 5550);
    expect(shareOfRead(1140, FIGURES)).toBe("19.3% of read");
    expect(levelCorrectShare({ ...FIGURES, level_correct: 0, billed_higher: 0, billed_lower: 0 })).toBeNull();
  });

  it("says how long reading has left in minutes below an hour and in hours above", () => {
    expect(timeLeft(null)).toBeNull();
    expect(timeLeft(0)).toBeNull();
    expect(timeLeft(1)).toBe("About 1 minute left");
    expect(timeLeft(45)).toBe("About 45 minutes left");
    expect(timeLeft(420)).toBe("About 7 hours left");
  });

  it("shows coder agreement only once coder levels are compared", () => {
    expect(agreement(FIGURES)).toEqual({ value: "88.1%", note: "310 notes compared" });
    expect(agreement({ ...FIGURES, compared: 0, agreed: 0 })).toEqual({ value: "—", note: "No coder levels yet" });
  });

  it("names the estimate, counts what could not be priced, and shows only a lower level as money to revert", () => {
    expect(revertNote(FIGURES)).toBe("Medicare national estimate");
    expect(revertNote({ ...FIGURES, unpriced: 3 })).toBe("Medicare national estimate · 3 notes not priced");
    expect(toRevert(-41.8)).toBe("$41.80");
    expect(toRevert(12)).toBe("—");
    expect(toRevert(null)).toBe("—");
  });

  it("counts a patient seen often in two months once", () => {
    const visit = { provider_id: "p1", month: "2025-10", visits: 6, notes: [] };
    const patients = [
      { ...visit, patient_name: "Marion Hale" },
      { ...visit, month: "2025-11", patient_name: "HALE MARION" },
      { ...visit, patient_name: "Jonah Pike" },
    ];
    expect(patientCount(patients)).toBe(2);
  });

  it("names each note's status from its outcome, else whether it was read", () => {
    expect(outcomeView({ status: "audited", outcome: "missing_modifier" })).toEqual({ tone: "warn", label: "Missing modifier" });
    expect(outcomeView({ status: "ready", outcome: null }).label).toBe("Visit level not confirmed");
    expect(outcomeView({ status: "failed", outcome: null }).label).toBe("Not read");
    expect(auditNoteHref("note-1", "project-1")).toBe("/notes/note-1?project=project-1");
  });

  it("writes every visit when the project reads all codes", () => {
    expect(projectCodes({ billed_codes: null })).toBe("Every visit");
    expect(projectCodes({ billed_codes: ["99310", "99309"] })).toBe("99310, 99309");
  });
});
