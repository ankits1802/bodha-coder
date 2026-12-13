import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CostlyNotesPanel } from "../CostlyNotesPanel";
import { COSTLY_HILLSIDE } from "./spendFixtures";

const LAKESIDE_NOTE = { ...COSTLY_HILLSIDE, note_id: "9a8b7c6d-1111-4222-8333-944455556666", practice_name: "Lakeside", cost_usd: 0.25, reads: 2 };

describe("Costly notes", () => {
  it("lists each note over the line with its practice, readings and cost, costliest first", () => {
    render(<CostlyNotesPanel costly={{ threshold_usd: 0.2, total: 2, items: [COSTLY_HILLSIDE, LAKESIDE_NOTE] }} showPractice />);

    const panel = screen.getByRole("region", { name: "Costly notes" });
    expect(within(panel).getByText("Over $0.20 each")).toBeInTheDocument();
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("cell").map((cell) => cell.textContent).slice(0, 4))).toEqual([
      ["Hillside", "Noor Patel", "5f1c9a7e", "1"],
      ["Lakeside", "Noor Patel", "9a8b7c6d", "2"],
    ]);
    expect(within(rows[1] as HTMLElement).getByText("$0.25")).toBeInTheDocument();
  });

  it("leaves the practice out on a practice's own page and counts what is not shown", () => {
    render(<CostlyNotesPanel costly={{ threshold_usd: 0.2, total: 140, items: [COSTLY_HILLSIDE] }} showPractice={false} />);

    expect(screen.queryByRole("columnheader", { name: "Practice" })).not.toBeInTheDocument();
    expect(screen.getByText("1 of 140")).toBeInTheDocument();
  });

  it("shows a dash for a note with no reading time", () => {
    render(<CostlyNotesPanel costly={{ threshold_usd: 0.2, total: 1, items: [{ ...COSTLY_HILLSIDE, last_read_at: null }] }} showPractice />);

    const cells = within(screen.getAllByRole("row")[1] as HTMLElement).getAllByRole("cell");
    expect(cells.at(-1)).toHaveTextContent("—");
  });

  it("says when no note passed the line", () => {
    render(<CostlyNotesPanel costly={{ threshold_usd: 0.2, total: 0, items: [] }} showPractice />);

    expect(screen.getByText("No costly notes in this range")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
