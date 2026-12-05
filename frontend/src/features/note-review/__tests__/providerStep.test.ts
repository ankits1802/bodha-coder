import { describe, expect, it } from "vitest";
import { providerStepLine } from "../providerStep";
import { finding, noteDetail } from "./fixtures";

const ASKING = { ask_lower_acceptance: true, ask_raise_approval: true };

function detail(group: "billed_higher" | "billed_lower" | "level_correct", choice: "accept" | "keep", reachable = true) {
  const base = noteDetail([finding({ kind: "em", key: "em", action: "lower", code_before: "99215", code_after: "99214", choice })]);
  return { ...base, note: { ...base.note, level_group: group, provider: { ...base.note.provider, reachable } } };
}

describe("the claim bar's provider step", () => {
  it("says approving a lower level asks the provider, and nothing when the practice turned it off", () => {
    expect(providerStepLine(detail("billed_higher", "accept"), ASKING)).toBe(
      "Approving asks the provider about 99214. The claim waits for the answer.",
    );
    expect(providerStepLine(detail("billed_higher", "accept"), { ...ASKING, ask_lower_acceptance: false })).toBeNull();
  });

  it("says nothing when the coder keeps the billed level or the level is correct", () => {
    expect(providerStepLine(detail("billed_higher", "keep"), ASKING)).toBeNull();
    expect(providerStepLine(detail("level_correct", "accept"), ASKING)).toBeNull();
  });

  it("says approving a higher level asks the provider when the practice wants that", () => {
    expect(providerStepLine(detail("billed_lower", "accept"), ASKING)).toBe(
      "Approving asks the provider to approve 99214. The claim waits for the answer.",
    );
  });

  it("promises no question to a provider with no email or phone on file", () => {
    expect(providerStepLine(detail("billed_higher", "accept", false), ASKING)).toBeNull();
    expect(providerStepLine(detail("billed_lower", "accept", false), ASKING)).toBe(
      "The provider has no email or phone on file to approve 99214.",
    );
  });
});
