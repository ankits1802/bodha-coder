import { describe, expect, it } from "vitest";
import { supportedBecause, visitLevel } from "../visitLevel";
import { finding } from "./fixtures";
import { DOWNCODED, ROWS, UPCODED } from "./visitFixtures";

describe("visitLevel", () => {
  it("reads the rows, gaps, items not counted in full and quotes not found", () => {
    const level = visitLevel(UPCODED);
    expect(level?.verdict).toBe("upcoded");
    expect(level?.rows.map((row) => [row.element, row.needed, row.shown, row.met])).toEqual([
      ["problems", "Moderate", "Moderate", true],
      ["data", "Moderate", "Straightforward", false],
      ["risk", "Moderate", "Low", false],
      ["time", 30, null, false],
    ]);
    expect(level?.gaps).toHaveLength(3);
    expect(level?.notCounted).toEqual([
      { label: "metoprolol", reason: "no_effect_assessed" },
      { label: "Nursing notes", reason: "internal_record" },
    ]);
    expect(level?.dropped).toEqual([{ item: "CBC", quote: "CBC reviewed, normal" }]);
    expect(level?.blocked).toBeNull();
  });

  it("has no card for a reading stored before the visit-level table, or for another finding", () => {
    expect(visitLevel(finding({ kind: "em", key: "em", action: "lower", detail: { mdm_level: "Low" } }))).toBeNull();
    expect(visitLevel(finding({ detail: { levels: ROWS } }))).toBeNull();
  });

  it("reads which check lowered Bodha's reading of the note, and nothing when none did", () => {
    expect(visitLevel(UPCODED)?.rail).toEqual({ code: "99309", kind: "mdm" });
    expect(visitLevel(DOWNCODED)?.rail).toBeNull();
    expect(visitLevel({ ...UPCODED, detail: { ...UPCODED.detail, rail: "guess" } })?.rail).toBeNull();
    expect(visitLevel({ ...UPCODED, detail: { ...UPCODED.detail, model_code: null } })?.rail).toBeNull();
  });

  it("keeps what follows because in the reasoning", () => {
    expect(supportedBecause("Billed 99308; the note supports 99309 because risk is Moderate.")).toBe("risk is Moderate.");
    expect(supportedBecause("Risk is Moderate.")).toBe("Risk is Moderate.");
  });
});
