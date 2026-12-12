import { describe, expect, it } from "vitest";
import { fixKind, fixText } from "../fixes";

describe("what to fix, in the provider's words", () => {
  it("shows the words the practice sent, with the kind under them", () => {
    const fix = { kind: "diagnosis", text: "Please document the stage of the kidney disease.", element: null } as const;
    expect(fixText(fix)).toBe("Please document the stage of the kidney disease.");
    expect(fixKind(fix)).toBe("Diagnosis detail");
  });

  it("names each short element of the visit level in plain words, and the level itself when none is named", () => {
    expect(fixText({ kind: "visit_level", text: null, element: "data" })).toBe("Results or records you reviewed");
    expect(fixText({ kind: "visit_level", text: null, element: null })).toBe("What supports the visit level");
    expect(fixKind({ kind: "visit_level", text: null, element: "data" })).toBe("Visit level");
  });

  it("falls back to a plain line when the server held back words that named a code or money", () => {
    expect(fixText({ kind: "other", text: null, element: null })).toBe("A question about your note");
    expect(fixKind({ kind: "other", text: null, element: null })).toBe("Question");
  });
});
