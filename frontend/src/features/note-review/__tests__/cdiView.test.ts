import { describe, expect, it } from "vitest";
import { medicalNecessity, meatMissed, meatRows, priorityTone } from "../cdiView";
import { DIABETES, LIPIDS, NECESSITY_MET, REPLACED, SUSPECT, analysis } from "./cdiFixtures";
import { finding, noteDetail } from "./fixtures";

describe("medical necessity", () => {
  it("reads met or not met from the audit's medical-necessity standard", () => {
    expect(medicalNecessity(noteDetail([], analysis([NECESSITY_MET])))).toEqual({ met: true, note: "Follow-up of diabetes and blood pressure" });
    expect(medicalNecessity(noteDetail([], analysis([{ ...NECESSITY_MET, compliant: false, note: "" }])))).toEqual({ met: false, note: null });
    expect(medicalNecessity(noteDetail([], analysis([{ standard: "Legibility", compliant: true, note: "" }])))).toBeNull();
  });

  it("is not met while the read names a No medical necessity risk", () => {
    const risk = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, title: "No medical necessity", reasoning: "Document medical necessity clearly" });
    expect(medicalNecessity(noteDetail([risk], analysis([NECESSITY_MET])))).toEqual({ met: false, note: "Follow-up of diabetes and blood pressure" });
    expect(medicalNecessity(noteDetail([risk]))).toEqual({ met: false, note: "Document medical necessity clearly" });
  });
});

describe("MEAT for each condition", () => {
  it("shows what each diagnosis finding stores, and no rating where none is stored", () => {
    expect(meatRows([DIABETES, LIPIDS, SUSPECT, REPLACED]).map((row) => [row.code, row.state])).toEqual([
      ["E11.65", "met"],
      ["E78.5", "not_met"],
      ["R05.9", "uncertain"],
      ["E11.65", "unknown"],
    ]);
    expect(meatRows([finding({ key: "hcc:18", detail: { meat: "x", status: "supported" } }), finding({})])).toEqual([]);
    expect(meatRows([DIABETES, LIPIDS]).map((row) => row.elements)).toEqual([null, null]);
  });

  it("reads each element's state and quote, keeps a quote only where one was claimed, and leaves the rest unrated", () => {
    const stored = {
      monitor: { state: "no", quote: "BP stable" },
      evaluate: { state: "met", quote: "A1c 8.4" },
      assess: { state: "not_found", quote: "Diabetes improving" },
      treat: { state: "guessed", quote: "metformin" },
    };
    const [rated, unrated] = meatRows([finding({ ...DIABETES, detail: { ...DIABETES.detail, meat_elements: stored } }), LIPIDS]);
    expect(rated?.elements).toEqual([
      { name: "monitor", state: "no", quote: null },
      { name: "evaluate", state: "met", quote: "A1c 8.4" },
      { name: "assess", state: "not_found", quote: "Diabetes improving" },
      { name: "treat", state: "unrated", quote: null },
    ]);
    expect(unrated?.elements?.map((element) => element.state)).toEqual(["unrated", "unrated", "unrated", "unrated"]);
    expect(rated?.state).toBe("met");
  });
});

describe("the summaries on the rows", () => {
  it("dots each gap's priority and counts the conditions whose MEAT is not met", () => {
    expect([priorityTone("High"), priorityTone("Medium"), priorityTone("Low"), priorityTone(null)]).toEqual(["bad", "warn", "low", "neutral"]);
    expect(meatMissed(meatRows([DIABETES, LIPIDS, SUSPECT]))).toBe(1);
  });
});
