import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ProviderFix } from "@/lib/api/types";
import { FixCard } from "../FixCard";
import { fixKind, fixText, orderedFixes } from "../fixes";

const QUESTION: ProviderFix = { kind: "diagnosis", text: "What stage is the kidney disease?", element: null, section: "questions" };
const FINDING: ProviderFix = { kind: "finding", text: "Please review and document, if it applies to this visit: the plan.", element: null, section: "finding" };
const GAP: ProviderFix = { kind: "diagnosis", text: "Please document any further detail you can confirm about “CKD”.", element: null, section: "specificity" };
const SIGNATURE: ProviderFix = { kind: "missing", text: "Please document the provider signature if it applies to this visit.", element: null, section: "missing" };

describe("what to fix, in the provider's words", () => {
  it("shows the words the practice sent, with the kind under them", () => {
    const fix = { kind: "diagnosis", text: "Please document the stage of the kidney disease.", element: null, section: "specificity" } as const;
    expect(fixText(fix)).toBe("Please document the stage of the kidney disease.");
    expect(fixKind(fix)).toBe("Diagnosis detail");
  });

  it("names each short element of the visit level in plain words, and the level itself when none is named", () => {
    expect(fixText({ kind: "visit_level", text: null, element: "data", section: "missing" })).toBe("Results or records you reviewed");
    expect(fixText({ kind: "visit_level", text: null, element: null, section: "missing" })).toBe("What supports the visit level");
    expect(fixKind({ kind: "visit_level", text: null, element: "data", section: "missing" })).toBe("Visit level");
  });

  it("names an item from Missing from the note and from Findings by its To fix section, whatever its words say", () => {
    expect(fixKind(SIGNATURE)).toBe("Missing from the note");
    expect(fixKind(FINDING)).toBe("Point to review");
  });

  it("falls back to a plain line when the server held back words that named a code or money", () => {
    expect(fixText({ kind: "other", text: null, element: null, section: "questions" })).toBe("A question about your note");
    expect(fixKind({ kind: "other", text: null, element: null, section: "questions" })).toBe("Question");
  });

  it("lists what is missing first, then specificity, then the findings, and the questions last, as To fix does", () => {
    expect(orderedFixes([QUESTION, FINDING, GAP, SIGNATURE])).toEqual([SIGNATURE, GAP, FINDING, QUESTION]);
    render(<FixCard fixes={[QUESTION, FINDING, GAP, SIGNATURE]} />);
    const rows = within(screen.getByRole("region", { name: "What to fix" })).getAllByRole("listitem");
    expect(rows.map((row) => row.firstChild?.textContent)).toEqual([SIGNATURE.text, GAP.text, FINDING.text, QUESTION.text]);
  });
});
