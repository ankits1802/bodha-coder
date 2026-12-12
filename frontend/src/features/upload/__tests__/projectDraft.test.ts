import { describe, expect, it } from "vitest";
import { EVERY_VISIT, FOCUS_CODE, OTHER_CODES, chosenCodes, draftProblems, emptyDraft, projectBody, type ProjectDraft } from "../projectDraft";

const READY: ProjectDraft = { ...emptyDraft("provider-1"), name: "  Two-year chart review ", start: "2025-01-01", end: "2026-11-30" };

describe("project draft", () => {
  it("reads every visit as no code filter, the focus code alone, or the codes written once each", () => {
    expect(chosenCodes({ ...READY, codes: EVERY_VISIT })).toBeNull();
    expect(chosenCodes({ ...READY, codes: FOCUS_CODE })).toEqual(["99310"]);
    expect(chosenCodes({ ...READY, codes: OTHER_CODES, otherCodes: "99309, 99310; 99309" })).toEqual(["99309", "99310"]);
  });

  it("names what is missing before a project can be made", () => {
    expect(draftProblems(emptyDraft("provider-1"))).toEqual(["name", "dates"]);
    expect(draftProblems({ ...READY, codes: OTHER_CODES, otherCodes: "" })).toEqual(["codes"]);
    expect(draftProblems({ ...READY, codes: OTHER_CODES, otherCodes: "99310, nonsense!" })).toEqual(["codes"]);
    expect(draftProblems(READY)).toEqual([]);
  });

  it("builds the request only from a complete draft", () => {
    expect(projectBody(emptyDraft("provider-1"))).toBeNull();
    expect(projectBody({ ...READY, codes: FOCUS_CODE })).toEqual({
      name: "Two-year chart review",
      provider_id: "provider-1",
      starts_on: "2025-01-01",
      ends_on: "2026-11-30",
      billed_codes: ["99310"],
    });
  });
});
