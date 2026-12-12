import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { VisitLevelRows } from "../components/VisitLevelRows";
import { VisitWhy } from "../components/VisitWhy";
import { visitLevel } from "../visitLevel";
import { ROWS, UPCODED } from "./visitFixtures";

const RECOMMENDATION =
  "Documentation supports only Low MDM – 99308. To meet Moderate MDM, document: Table C (any one element should qualify): (i) prescription drug management. Document only work actually done at this visit.";
const CHECKLIST = [
  { table: "Table A", item: "Stable / uncomplicated", mark: "yes" },
  { table: "Table A", item: "2 Stable Chronic / Complicated / Exacerbated / Undiagnosed New problem", mark: "yes" },
  { table: "Table B", item: "Independent Historian", mark: "not_mentioned" },
  { table: "Table C", item: "Prescription drug management / minor procedure", mark: "not_mentioned" },
];
const CODED = {
  ...UPCODED,
  detail: {
    ...UPCODED.detail,
    levels: [
      { ...ROWS[0], component: "present" },
      { ...ROWS[1], component: "absent" },
      { ...ROWS[2], component: "absent" },
      { ...ROWS[3], component: null },
    ],
    recommendation: RECOMMENDATION,
    checklist: CHECKLIST,
  },
};

function row(name: RegExp): HTMLElement {
  return screen.getByRole("button", { name });
}

function checklistLine(table: string, item: string): HTMLElement {
  const part = screen.getByRole("heading", { name: `Checklist · ${table}` }).parentElement as HTMLElement;
  return within(part).getByText(item).closest("li") as HTMLElement;
}

describe("the coders' tables", () => {
  it("reads each table's verdict at the billed level, the checklist and the recommendation", () => {
    const level = visitLevel(CODED);
    expect(level?.rows.map((item) => item.component)).toEqual(["present", "absent", "absent", null]);
    expect(level?.recommendation).toBe(RECOMMENDATION);
    expect(level?.checklist).toEqual(CHECKLIST);
    expect(visitLevel(UPCODED)?.rows.every((item) => item.component === null)).toBe(true);
    expect(visitLevel(UPCODED)?.checklist).toEqual([]);
    expect(visitLevel(UPCODED)?.recommendation).toBeNull();
  });

  it("shows each table as the coders mark it in the element table and falls back to Met or Short for time and older readings", () => {
    const level = visitLevel(CODED);
    if (!level) throw new Error("no visit level");
    render(<VisitLevelRows rows={level.rows} />);
    const table = screen.getByRole("table", { name: "What the billed level needs and what the note shows" });
    expect(within(table).getByText("Required component present")).toBeInTheDocument();
    expect(within(table).getAllByText("Required component absent")).toHaveLength(2);
    expect(within(table).getByText("Short")).toBeInTheDocument();
    expect(within(table).getByRole("rowheader", { name: "Number and Complexity of Problems Addressed" })).toBeInTheDocument();
  });

  it("takes each Why row's verdict from the reading rather than working it out from Met and Short", () => {
    const levels = [{ ...ROWS[0], component: "present" }, { ...ROWS[1], component: "not_required" }, { ...ROWS[2], component: "absent" }, ROWS[3]];
    render(<VisitWhy em={{ ...CODED, detail: { ...CODED.detail, levels } }} />);
    expect(row(/^Number and Complexity of Problems Addressed/)).toHaveTextContent("Required component present");
    expect(row(/^Amount and\/or Complexity of Data/)).toHaveTextContent("Not required");
    expect(row(/^Amount and\/or Complexity of Data/)).toHaveTextContent("Straightforward");
    expect(row(/^Risk of Complications/)).toHaveTextContent("Required component absent");
  });

  it("lists each table's checklist lines inside its own row, marked Yes or Not mentioned", async () => {
    const user = userEvent.setup();
    render(<VisitWhy em={CODED} />);
    expect(checklistLine("Table A", "Stable / uncomplicated")).toHaveTextContent("Yes");
    expect(checklistLine("Table A", "2 Stable Chronic / Complicated / Exacerbated / Undiagnosed New problem")).toHaveTextContent("Yes");
    expect(screen.queryByText("Prescription drug management / minor procedure")).toBeNull();
    await user.click(row(/^Risk of Complications/));
    expect(checklistLine("Table C", "Prescription drug management / minor procedure")).toHaveTextContent("Not mentioned");
    await user.click(row(/^Amount and\/or Complexity of Data/));
    expect(checklistLine("Table B", "Independent Historian")).toHaveTextContent("Not mentioned");
  });

  it("draws no checklist for a reading made before the coders' checklist", () => {
    render(<VisitWhy em={UPCODED} />);
    expect(screen.queryByRole("heading", { name: /^Checklist/ })).toBeNull();
  });

  it("leads what the billed code needs with the coders' recommendation instead of the gaps", async () => {
    const user = userEvent.setup();
    render(<VisitWhy em={CODED} />);
    const needs = row(/^What 99309 needs/);
    expect(needs).toHaveTextContent("Not met");
    await user.click(needs);
    expect(screen.getByText(RECOMMENDATION)).toBeInTheDocument();
    expect(screen.queryByText("To support 99309 the note needs one of:")).toBeNull();
  });

  it("shows the next level's recommendation and needs for a visit not billed higher", async () => {
    const user = userEvent.setup();
    const next = "Document the response to the new dose.";
    const supported = { ...CODED, action: "keep" as const, code_after: "99309", detail: { ...CODED.detail, verdict: "supported", gaps: [], next_level_needs: [next] } };
    render(<VisitWhy em={supported} />);
    const needs = row(/^What the next level needs/);
    expect(needs).toHaveTextContent("2 items");
    await user.click(needs);
    expect(screen.getByText(RECOMMENDATION)).toBeInTheDocument();
    expect(screen.getByText(next)).toBeInTheDocument();
  });

  it("does not call a billed-higher visit short of its billed code when nothing about the billed code is shown", () => {
    const next = "Document the response to the new dose.";
    const capped = { ...UPCODED, detail: { ...UPCODED.detail, gaps: [], next_level_needs: [next] } };
    render(<VisitWhy em={capped} />);
    expect(screen.queryByRole("button", { name: /^What 99309 needs/ })).toBeNull();
    expect(row(/^What the next level needs/)).toHaveTextContent("1 item");
  });

  it("falls back to the next level's needs when the reading has no recommendation", async () => {
    const user = userEvent.setup();
    const next = "Document the response to the new dose.";
    const older = { ...UPCODED, action: "keep" as const, code_after: "99309", detail: { ...UPCODED.detail, verdict: "supported", gaps: [], next_level_needs: [next] } };
    render(<VisitWhy em={older} />);
    const needs = row(/^What the next level needs/);
    expect(needs).toHaveTextContent("1 item");
    await user.click(needs);
    expect(screen.getByRole("heading", { name: "Next level needs" })).toBeInTheDocument();
    expect(screen.getByText(next)).toBeInTheDocument();
  });
});
