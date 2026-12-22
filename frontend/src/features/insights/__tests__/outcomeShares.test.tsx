import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { OutcomeBar } from "../components/OutcomeBar";
import { outcomeTotal } from "../insightMath";

const OUTCOMES = { matched: 6, billed_too_low: 1, billed_too_high: 3, diagnosis_changes: 5 };

describe("outcome shares", () => {
  it("are shares of the visits, so a diagnosis change does not lower the share that matched", () => {
    expect(outcomeTotal(OUTCOMES)).toBe(10);
    render(<OutcomeBar outcomes={OUTCOMES} />);
    const bar = screen.getByRole("img", {
      name: "60% matched, 10% billed too low, 50% diagnosis changes, 30% billed too high",
    });
    expect(bar.children).toHaveLength(3);
  });
});
