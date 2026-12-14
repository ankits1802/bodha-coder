import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EvidenceRow } from "../components/OverviewSections";
import { VisitWhy } from "../components/VisitWhy";
import { QuoteFocusContext } from "../quoteFocus";
import { DOWNCODED, ROWS, UPCODED } from "./visitFixtures";

const TABLES = {
  problems: /^Number and Complexity of Problems Addressed/,
  data: /^Amount and\/or Complexity of Data to be Reviewed and Analyzed/,
  risk: /^Risk of Complications and\/or Morbidity or Mortality of Patient Management/,
};

function row(name: RegExp): HTMLElement {
  return screen.getByRole("button", { name });
}

describe("why the visit level", () => {
  it("leads with the reasoning and Bodha's own reading, then one open row per table with its verdict against the billed level", () => {
    render(<VisitWhy em={UPCODED} />);
    expect(screen.getByRole("heading", { name: "Why 99308" })).toHaveClass("text-heading-accent", "font-bold");
    expect(screen.getByText("Billed 99309; the note supports 99308 because the verified decision making is Low.")).toBeInTheDocument();
    expect(screen.getByText("Bodha's reading of the note gave 99309, above what the verified decision making supports")).toBeInTheDocument();
    expect(row(TABLES.problems)).toHaveAttribute("aria-expanded", "true");
    expect(row(TABLES.problems)).toHaveTextContent("Required component present");
    expect(row(TABLES.data)).toHaveAttribute("aria-expanded", "true");
    expect(row(TABLES.risk)).toHaveAttribute("aria-expanded", "true");
    expect(row(/^What 99309 needs/)).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: /^Rules and alternatives/ })).toBeNull();
    expect(row(TABLES.data)).toHaveTextContent("Required component absent");
    expect(row(TABLES.data)).toHaveTextContent("Straightforward");
    expect(screen.getByText("Hypertension")).toBeInTheDocument();
    expect(screen.getByText("· chronic, stable")).toBeInTheDocument();
  });

  it("keeps the rules and alternatives folded under the tables when the reading gives them", () => {
    render(<VisitWhy em={{ ...UPCODED, detail: { ...UPCODED.detail, why: { would_change: ["A prescription drug decision documented at this visit"] } } }} />);
    expect(row(/^Rules and alternatives/)).toHaveAttribute("aria-expanded", "false");
    expect(row(TABLES.risk)).toHaveAttribute("aria-expanded", "true");
  });

  it("shows each table's counted items, what did not count and why, and the quotes Bodha could not find, and folds a table on request", async () => {
    const user = userEvent.setup();
    render(<VisitWhy em={UPCODED} />);
    expect(screen.getByText("Nursing notes")).toBeVisible();
    expect(screen.getByText("· not counted: the facility's own record, not an outside note")).toBeVisible();
    expect(screen.getByText("CBC: “CBC reviewed, normal”")).toBeVisible();
    expect(screen.getByText("· counted as Low: no effect assessed, so low risk")).toBeVisible();
    await user.click(row(TABLES.data));
    expect(row(TABLES.data)).toHaveAttribute("aria-expanded", "false");
  });

  it("for a reading made before the coders' verdicts, calls a table not required once two others meet the billed level", () => {
    const met = ROWS.map((item) => (item.element === "risk" ? { ...item, met: true } : item));
    render(<VisitWhy em={{ ...UPCODED, detail: { ...UPCODED.detail, levels: met } }} />);
    expect(row(TABLES.data)).toHaveTextContent("Not required");
    expect(row(TABLES.risk)).toHaveTextContent("Required component present");
  });

  it("folds what the billed code needs into its own row, with the gaps when the reading has no recommendation", async () => {
    const user = userEvent.setup();
    render(<VisitWhy em={UPCODED} />);
    const needs = row(/^What 99309 needs/);
    expect(needs).toHaveTextContent("Not met");
    await user.click(needs);
    expect(screen.getByText("To support 99309 the note needs one of:")).toBeInTheDocument();
    expect(screen.getByText("prescription drug management and its effect assessed")).toBeInTheDocument();
  });

  it("words each reason an item did not count, and a reason it does not know yet from its key", () => {
    const items = [
      { element: "problems", kind: "diagnosis", label: "Back pain", quotes: [], level: null, counted: false, why: "not_listed" },
      { element: "problems", kind: "stable_chronic", label: "Gout", quotes: [], level: null, counted: false, why: "outside_the_window" },
      { element: "problems", kind: "multiple_morbidities_intensive", label: "Multiple morbidities", quotes: [], level: "High", counted: true, why: null },
    ];
    render(<VisitWhy em={{ ...UPCODED, detail: { ...UPCODED.detail, evidence_items: items } }} />);
    expect(screen.getByText("· not counted: not listed as a problem")).toBeInTheDocument();
    expect(screen.getByText("· not counted: outside the window")).toBeInTheDocument();
    expect(screen.getByText("· multiple morbidities requiring intensive management")).toBeInTheDocument();
  });

  it("explains a visit billed lower and the higher code it does not suggest", () => {
    render(<VisitWhy em={DOWNCODED} />);
    expect(screen.getByRole("heading", { name: "Why 99309" })).toBeInTheDocument();
    expect(screen.getByText("Billed 99308; the note supports 99309 because problems and risk are Moderate.")).toBeInTheDocument();
    expect(screen.getByText("99310 is not suggested: it is more than one level above the billed code")).toBeInTheDocument();
  });

  it("highlights a counted item's quote in the note when it is chosen", async () => {
    const focus = vi.fn();
    const user = userEvent.setup();
    const items = [{ element: "problems", kind: "stable_chronic", label: "Hypertension", quotes: ["Hypertension, stable"], level: "Low", counted: true, why: null }];
    render(
      <QuoteFocusContext value={{ focused: null, focus }}>
        <VisitWhy em={{ ...UPCODED, detail: { ...UPCODED.detail, evidence_items: items } }} />
      </QuoteFocusContext>,
    );
    await user.click(screen.getByRole("button", { name: "Show in the note: “Hypertension, stable”" }));
    expect(focus).toHaveBeenCalledWith("Hypertension, stable");
  });
});

describe("the evidence of the visit level", () => {
  it("folds the quotes and what the billed level needs against what the note shows", async () => {
    const user = userEvent.setup();
    render(<EvidenceRow em={{ ...UPCODED, evidence: ["Hypertension, stable"] }} inChanges={false} />);
    const toggle = screen.getByRole("button", { name: /^Evidence in the note/ });
    expect(toggle).toHaveTextContent("1 quote");
    await user.click(toggle);
    const table = screen.getByRole("table", { name: "What the billed level needs and what the note shows" });
    expect(within(table).getByRole("row", { name: /Risk/ })).toHaveTextContent("Short");
    expect(within(table).getByRole("row", { name: /Time/ })).toHaveTextContent("30 min");
  });
});
