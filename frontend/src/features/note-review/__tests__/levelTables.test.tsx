import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VisitLevelNotes } from "../components/VisitLevelNotes";
import { VisitLevelRows } from "../components/VisitLevelRows";
import { visitLevel } from "../visitLevel";
import { ROWS, UPCODED } from "./visitFixtures";

const RECOMMENDATION =
  "Documentation supports only Low MDM – 99308. To meet Moderate MDM, document: Table C (any one element should qualify): (i) prescription drug management. Document only work actually done at this visit.";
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
    checklist: [
      { table: "Table A", item: "Stable / uncomplicated", mark: "yes" },
      { table: "Table C", item: "Prescription drug management / minor procedure", mark: "not_mentioned" },
    ],
  },
};

describe("the coders' tables", () => {
  it("reads each table's verdict at the billed level, the checklist and the recommendation", () => {
    const level = visitLevel(CODED);
    expect(level?.rows.map((row) => row.component)).toEqual(["present", "absent", "absent", null]);
    expect(level?.recommendation).toBe(RECOMMENDATION);
    expect(level?.checklist).toEqual([
      { table: "Table A", item: "Stable / uncomplicated", mark: "yes" },
      { table: "Table C", item: "Prescription drug management / minor procedure", mark: "not_mentioned" },
    ]);
    expect(visitLevel(UPCODED)?.rows.every((row) => row.component === null)).toBe(true);
  });

  it("shows each table as the coders mark it and falls back to Met or Short for time and older readings", () => {
    const level = visitLevel(CODED);
    if (!level) throw new Error("no visit level");
    render(<VisitLevelRows rows={level.rows} />);
    const table = screen.getByRole("table", { name: "What the billed level needs and what the note shows" });
    expect(within(table).getByText("Required component present")).toBeInTheDocument();
    expect(within(table).getAllByText("Required component absent")).toHaveLength(2);
    expect(within(table).getByText("Short")).toBeInTheDocument();
    expect(within(table).getByRole("rowheader", { name: "Number and Complexity of Problems Addressed" })).toBeInTheDocument();
  });

  it("leads a billed-higher level with the recommendation and lists the checklist marks", () => {
    const level = visitLevel(CODED);
    if (!level) throw new Error("no visit level");
    render(<VisitLevelNotes level={level} em={CODED} />);
    expect(screen.getByText(RECOMMENDATION)).toBeInTheDocument();
    expect(screen.getByText("Table A · Stable / uncomplicated: Yes")).toBeInTheDocument();
    expect(screen.getByText("Table C · Prescription drug management / minor procedure: Not mentioned")).toBeInTheDocument();
  });
});
