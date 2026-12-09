import { describe, expect, it } from "vitest";
import { missingLines } from "../missing";

describe("what is missing, in plain words", () => {
  it("names each short element of the visit level and the generic support when one has no element", () => {
    expect(missingLines({ kind: "visit_level", count: 2, elements: ["data", "risk"] })).toEqual([
      "Results or records you reviewed",
      "Your decision on each medication or treatment",
    ]);
    expect(missingLines({ kind: "visit_level", count: 1, elements: [] })).toEqual(["What supports the visit level"]);
  });

  it("counts the other kinds without naming a condition, a diagnosis or a question", () => {
    expect(missingLines({ kind: "medical_necessity", count: 1, elements: [] })).toEqual(["Assessment and plan for 1 condition"]);
    expect(missingLines({ kind: "medical_necessity", count: 2, elements: [] })).toEqual(["Assessment and plan for 2 conditions"]);
    expect(missingLines({ kind: "diagnosis", count: 3, elements: [] })).toEqual(["More detail for 3 diagnoses"]);
    expect(missingLines({ kind: "other", count: 1, elements: [] })).toEqual(["1 question"]);
  });
});
