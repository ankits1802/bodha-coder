import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { NoteDetail } from "@/lib/api/types";
import { RefinedPlan } from "../components/RefinedPlan";
import { planParts, refinedPlanOf } from "../refinedPlan";
import { noteDetail } from "./fixtures";

const TEXT = "1. Chronic kidney disease [stage not documented], eGFR 48: [drug and decision not named].";

function withPlan(refined: string | null): Pick<NoteDetail, "analysis"> {
  return noteDetail([], { analysis: { cdi: { refinedAssessmentPlan: refined } } as never });
}

describe("the refined assessment and plan", () => {
  it("splits the text into plain runs and bracketed placeholders", () => {
    expect(planParts(TEXT)).toEqual([
      { text: "1. Chronic kidney disease ", placeholder: false },
      { text: "[stage not documented]", placeholder: true },
      { text: ", eGFR 48: ", placeholder: false },
      { text: "[drug and decision not named]", placeholder: true },
      { text: ".", placeholder: false },
    ]);
    expect(planParts("2. Hypertension, controlled.")).toEqual([{ text: "2. Hypertension, controlled.", placeholder: false }]);
  });

  it("is there only when the reading has one", () => {
    expect(refinedPlanOf(withPlan(`  ${TEXT}  `))).toBe(TEXT);
    expect(refinedPlanOf(withPlan("   "))).toBeNull();
    expect(refinedPlanOf(withPlan(null))).toBeNull();
    expect(refinedPlanOf(noteDetail([]))).toBeNull();
  });

  it("marks each placeholder and copies the text as written", async () => {
    const user = userEvent.setup();
    render(<RefinedPlan text={TEXT} />);

    const section = screen.getByRole("group", { name: "Suggested Assessment and Plan" });
    expect(within(section).getByRole("heading", { level: 4, name: "Suggested Assessment and Plan" })).toBeInTheDocument();
    expect(within(section).getByText("Written by Bodha")).toBeInTheDocument();
    const marks = section.querySelectorAll("mark");
    expect([...marks].map((mark) => mark.textContent)).toEqual([
      "Missing: [stage not documented] end of missing detail",
      "Missing: [drug and decision not named] end of missing detail",
    ]);
    await user.click(within(section).getByRole("button", { name: "Copy the suggested assessment and plan" }));
    expect(await navigator.clipboard.readText()).toBe(TEXT);
    expect(await within(section).findByRole("status")).toHaveTextContent("Copied");
  });
});
