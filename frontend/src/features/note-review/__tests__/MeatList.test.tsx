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

function rowOf(title: string): HTMLElement {
  const row = screen.getByText(title).closest("li");
  if (!row) throw new Error(`no row for ${title}`);
  return row;
}

function renderList(findings = [DIABETES, LIPIDS], focus = vi.fn()) {
  render(
    <QuoteFocusContext value={{ focused: null, focus }}>
      <MeatList rows={meatRows(findings)} />
    </QuoteFocusContext>,
  );
  return focus;
}

describe("MEAT by element", () => {
  it("marks each element of a condition with a name read aloud", () => {
    renderList();
    const row = rowOf("Type 2 diabetes");
    expect(within(row).getByRole("img", { name: "Monitor: not met" })).toBeInTheDocument();
    expect(within(row).getByRole("img", { name: "Evaluate: met" })).toBeInTheDocument();
    expect(within(row).getByRole("img", { name: "Assess: met" })).toBeInTheDocument();
    expect(within(row).getByRole("img", { name: "Treat: not found in the note" })).toBeInTheDocument();
    expect(within(row).getByText("MEAT met")).toBeInTheDocument();
    expect(within(row).getByText("A1c evaluated, metformin increased.")).toBeInTheDocument();
  });

  it("opens a condition to show each element's quote, and a quote marks itself in the note", async () => {
    const user = userEvent.setup();
    const focus = renderList();
    const toggle = screen.getByRole("button", { name: "Type 2 diabetes E11.65 MEAT met" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: "Show in the note: “Type 2 diabetes with hyperglycemia”" })).not.toBeInTheDocument();

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getByRole("button", { name: "Show in the note: “Type 2 diabetes with hyperglycemia”" }));
    expect(focus).toHaveBeenCalledWith("Type 2 diabetes with hyperglycemia");
    expect(screen.getByText("Not found in the note")).toBeInTheDocument();
    expect(screen.getByText("“increase metformin to 2000 mg”")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /increase metformin to 2000 mg/ })).not.toBeInTheDocument();
  });

  it("dashes a condition read without elements beside one read with them, with nothing to open", () => {
    renderList();
    const row = rowOf("Hyperlipidemia");
    for (const name of ["Monitor", "Evaluate", "Assess", "Treat"]) {
      expect(within(row).getByRole("img", { name: `${name}: not rated` })).toBeInTheDocument();
    }
    expect(within(row).queryByRole("button")).not.toBeInTheDocument();
  });

  it("draws a reading stored before the elements as before, with no marks and no button", () => {
    renderList([LIPIDS]);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(rowOf("Hyperlipidemia")).toHaveTextContent("Hyperlipidemia E78.5 MEAT met");
  });
});
