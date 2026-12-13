import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { meatRows } from "../cdiView";
import { MeatList } from "../components/MeatList";
import { QuoteFocusContext } from "../quoteFocus";
import { finding } from "./fixtures";

const ELEMENTS = {
  monitor: { state: "no", quote: "" },
  evaluate: { state: "met", quote: "A1c 8.4 on 11/02" },
  assess: { state: "met", quote: "Type 2 diabetes with hyperglycemia" },
  treat: { state: "not_found", quote: "increase metformin to 2000 mg" },
};
const DIABETES = finding({
  key: "dx:E11.65",
  code_before: "E11.65",
  title: "Type 2 diabetes",
  evidence: ["A1c 8.4 on 11/02"],
  detail: { meat: "A1c evaluated, metformin increased.", status: "supported", meat_elements: ELEMENTS },
});
const LIPIDS = finding({ key: "dx:E78.5", code_before: "E78.5", title: "Hyperlipidemia", detail: { meat: "Statin continued.", status: "supported" } });

function renderList(findings = [DIABETES, LIPIDS], focus = vi.fn()) {
  render(
    <QuoteFocusContext value={{ focused: null, focus }}>
      <MeatList rows={meatRows(findings)} />
    </QuoteFocusContext>,
  );
  return focus;
}

function toggleOf(title: string): HTMLElement {
  return screen.getByRole("button", { name: new RegExp(`^${title} `) });
}

describe("MEAT by element", () => {
  it("summarises each condition on its row: the code, each element's mark read aloud and the MEAT word", () => {
    renderList();
    const toggle = toggleOf("Type 2 diabetes");
    expect(toggle).toHaveAccessibleName(
      "Type 2 diabetes E11.65 Monitor: not met, Evaluate: met, Assess: met, Treat: not found in the note, Met",
    );
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("A1c evaluated, metformin increased.")).not.toBeInTheDocument();
  });

  it("opens a condition to its sentence and each element's quote, and a quote marks itself in the note", async () => {
    const user = userEvent.setup();
    const focus = renderList();
    const toggle = toggleOf("Type 2 diabetes");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("A1c evaluated, metformin increased.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show in the note: “Type 2 diabetes with hyperglycemia”" }));
    expect(focus).toHaveBeenCalledWith("Type 2 diabetes with hyperglycemia");
    expect(screen.getByText("Not found in the note")).toBeInTheDocument();
    expect(screen.getByText("“increase metformin to 2000 mg”")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /increase metformin to 2000 mg/ })).not.toBeInTheDocument();
    expect(screen.getByText("Not documented")).toBeInTheDocument();
  });

  it("dashes a condition read without elements beside one read with them", () => {
    renderList();
    expect(toggleOf("Hyperlipidemia")).toHaveAccessibleName(
      "Hyperlipidemia E78.5 Monitor: not rated, Evaluate: not rated, Assess: not rated, Treat: not rated, Met",
    );
  });

  it("opens a reading stored before the elements to its sentence, with no marks", async () => {
    const user = userEvent.setup();
    renderList([LIPIDS]);
    const toggle = toggleOf("Hyperlipidemia");
    expect(toggle).toHaveAccessibleName("Hyperlipidemia E78.5 Met");
    await user.click(toggle);
    expect(within(toggle.closest("li") as HTMLElement).getByText("Statin continued.")).toBeInTheDocument();
  });

  it("reads each element line once, with its state said once", async () => {
    const user = userEvent.setup();
    renderList([DIABETES]);
    await user.click(toggleOf("Type 2 diabetes"));
    const row = screen.getByRole("button", { name: /^Type 2 diabetes / }).closest("li") as HTMLElement;
    const lines = within(row).getAllByRole("listitem").filter((line) => /^(Monitor|Evaluate|Assess|Treat)/.test(line.textContent ?? ""));
    expect(lines.map((line) => line.textContent)).toEqual([
      "MonitorNot documented",
      "Evaluate, met“A1c 8.4 on 11/02”",
      "Assess, met“Type 2 diabetes with hyperglycemia”",
      "TreatNot found in the note“increase metformin to 2000 mg”",
    ]);
  });

  it("opens a condition with no sentence, marks or quotes to a short line instead of nothing", async () => {
    const user = userEvent.setup();
    const bare = finding({ key: "dx:I10", code_before: "I10", title: "Hypertension", evidence: [], detail: { status: "supported" } });
    renderList([bare]);
    await user.click(toggleOf("Hypertension"));
    expect(screen.getByText("No further detail")).toBeInTheDocument();
  });
});
