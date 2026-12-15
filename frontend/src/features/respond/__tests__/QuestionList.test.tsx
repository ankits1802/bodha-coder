import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AddendumQuestion } from "@/lib/api/types";
import { QuestionList } from "../QuestionList";

const GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:";
const NECESSITY_SENTENCE = "Please document the reason for this visit and the clinical need for the care you provided.";
const WEAK = "Medical documentation is weak. Vital signs are missing despite the diagnoses; the plan relies on a non-specific 'continue'.";
const OPEN = ["Other", "Doesn't apply"];

const NECESSITY: AddendumQuestion = { key: "written:n", text: NECESSITY_SENTENCE, topic: "Reason for the visit", context: [], options: OPEN, detail: WEAK };
const ANXIETY: AddendumQuestion = {
  key: "written:a",
  text: "Please document any further detail you can confirm about “Anxiety”.",
  topic: "Anxiety",
  context: [],
  options: OPEN,
  listing: { lead: GAP_LEAD, label: "Anxiety" },
};
const KIDNEY: AddendumQuestion = {
  key: "written:k",
  text: "Please document any further detail you can confirm about “CKD, stable”.",
  topic: "CKD, stable",
  context: [],
  options: OPEN,
  listing: { lead: GAP_LEAD, label: "CKD, stable" },
};
const STAGE: AddendumQuestion = { key: "dx:N18.30", text: "What stage is the kidney disease?", topic: "CKD, stable", context: [], options: ["Stage 3a", "Other"] };

async function openList(questions: AddendumQuestion[]) {
  const user = userEvent.setup();
  render(<QuestionList questions={questions} answers={{}} onAnswer={vi.fn()} />);
  await user.click(screen.getByRole("button", { name: `Questions · ${questions.length} to answer` }));
  return screen.getByRole("region", { name: "Questions" });
}

describe("the questions the provider answers", () => {
  it("asks the specificity sentence once and numbers each diagnosis under it, each with its own answer", async () => {
    const list = await openList([NECESSITY, ANXIETY, KIDNEY, STAGE]);
    expect(within(list).getAllByText(GAP_LEAD)).toHaveLength(1);
    const cards = within(list).getAllByRole("group");
    expect(cards.map((card) => card.querySelector("legend")?.textContent)).toEqual([
      `1. ${NECESSITY_SENTENCE}`,
      "2. Anxiety",
      "3. CKD, stable",
      "4. What stage is the kidney disease?",
    ]);
    expect(within(list).getByRole("group", { name: "2. Anxiety" })).toHaveAccessibleDescription(GAP_LEAD);
    expect(within(list).getByRole("group", { name: "3. CKD, stable" })).toHaveAccessibleDescription(GAP_LEAD);
    expect(within(list).getByRole("group", { name: "4. What stage is the kidney disease?" })).not.toHaveAccessibleDescription();
    expect(within(within(list).getByRole("group", { name: "3. CKD, stable" })).getByRole("textbox", { name: "Your answer" })).toBeInTheDocument();
  });

  it("says what is weak under the medical necessity question", async () => {
    const list = await openList([NECESSITY]);
    expect(within(within(list).getByRole("group", { name: `1. ${NECESSITY_SENTENCE}` })).getByText(WEAK)).toBeInTheDocument();
  });
});
