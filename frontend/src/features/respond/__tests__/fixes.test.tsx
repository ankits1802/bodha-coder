import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ProviderFix } from "@/lib/api/types";
import { FixCard } from "../FixCard";
import { fixKind, fixLines, fixText, orderedFixes } from "../fixes";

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

const GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:";
const FINDING_LEAD = "Please review and document, if they apply to this visit:";
const NECESSITY_SENTENCE = "Please document the reason for this visit and the clinical need for the care you provided.";
const WEAK = "Medical documentation is weak. Vital signs are missing despite the diagnoses; the plan relies on a non-specific 'continue'.";

function listed(fix: ProviderFix, lead: string, label: string): ProviderFix {
  return { ...fix, listing: { lead, label } };
}

const CKD = listed(GAP, GAP_LEAD, "CKD");
const ANXIETY = listed({ ...GAP, text: "Please document any further detail you can confirm about “Anxiety”." }, GAP_LEAD, "Anxiety");
const PLAN = listed(FINDING, FINDING_LEAD, "the plan");
const NECESSITY: ProviderFix = { kind: "medical_necessity", text: NECESSITY_SENTENCE, element: null, section: "necessity", detail: WEAK, listing: null };

describe("what to fix, one sentence per section", () => {
  it("lists the diagnoses under the specificity sentence and the findings under theirs, as To fix does", () => {
    render(<FixCard fixes={[QUESTION, PLAN, ANXIETY, CKD, NECESSITY, SIGNATURE]} />);
    const card = screen.getByRole("region", { name: "What to fix" });
    expect(within(card).getByText("6")).toBeInTheDocument();
    const lines = [...(within(card).getAllByRole("list")[0]?.children ?? [])];
    expect(lines.map((line) => line.firstChild?.textContent)).toEqual([SIGNATURE.text, NECESSITY_SENTENCE, GAP_LEAD, FINDING_LEAD, QUESTION.text]);
    expect(within(lines[2] as HTMLElement).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Anxiety", "CKD"]);
    expect(within(lines[2] as HTMLElement).getByText("Diagnosis detail")).toBeInTheDocument();
    expect(within(lines[3] as HTMLElement).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["the plan"]);
    expect(within(card).queryByText("Please document any further detail you can confirm about “CKD”.")).not.toBeInTheDocument();
  });

  it("shows what is weak under the medical necessity sentence", () => {
    render(<FixCard fixes={[NECESSITY]} />);
    const [line] = within(screen.getByRole("region", { name: "What to fix" })).getAllByRole("listitem");
    expect(line).toHaveTextContent(`${NECESSITY_SENTENCE}${WEAK}Medical necessity`);
  });

  it("keeps an item sent in other words in its own line", () => {
    const edited: ProviderFix = { ...GAP, text: "Please document the stage of the CKD." };
    expect(fixLines([CKD, edited]).map((line) => [line.lead, line.items.length])).toEqual([
      [GAP_LEAD, 1],
      [null, 1],
    ]);
  });
});
