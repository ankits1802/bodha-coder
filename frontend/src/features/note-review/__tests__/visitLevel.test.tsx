import { describe, expect, it } from "vitest";
import { claimedCode, visitLevel } from "../visitLevel";
import { finding } from "./fixtures";
import { DOWNCODED, ROWS, UPCODED } from "./visitFixtures";

describe("visitLevel", () => {
  it("reads the rows, the gaps and what blocks a higher level", () => {
    const level = visitLevel(UPCODED);
    expect(level?.verdict).toBe("upcoded");
    expect(level?.rows.map((row) => [row.element, row.needed, row.shown, row.met])).toEqual([
      ["problems", "Moderate", "Moderate", true],
      ["data", "Moderate", "Straightforward", false],
      ["risk", "Moderate", "Low", false],
      ["time", 30, null, false],
    ]);
    expect(level?.gaps).toHaveLength(3);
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

  it("names the visit code the claim will carry: the suggestion once accepted, the billed code once kept", () => {
    expect(claimedCode({ ...UPCODED, choice: "accept" })).toBe("99308");
    expect(claimedCode({ ...UPCODED, choice: "keep" })).toBe("99309");
    expect(claimedCode({ ...UPCODED, choice: "accept", action: "review" })).toBeNull();
    expect(claimedCode({ ...UPCODED, choice: "accept", decide_again: true })).toBeNull();
    expect(claimedCode(undefined)).toBeNull();
  });
});
