import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ProviderLevelRow } from "@/lib/api/types";
import { LevelRows, rowLine } from "../LevelRows";

const ROWS: ProviderLevelRow[] = [
  { element: "problems", needed: "High", shown: "Moderate", met: false, quotes: ["Hypertension above goal"] },
  { element: "data", needed: "High", shown: "High", met: true, quotes: [] },
  { element: "risk", needed: "High", shown: null, met: false, quotes: [] },
  { element: "time", needed: 40, shown: 25, met: false, quotes: ["25 minutes"] },
];

describe("the visit level rows a provider sees", () => {
  it("say what the billed level needs and what the note shows, in minutes for time", () => {
    expect(rowLine(ROWS[0] as ProviderLevelRow)).toBe("Needs High · Note shows Moderate");
    expect(rowLine(ROWS[2] as ProviderLevelRow)).toBe("Needs High · Note shows nothing");
    expect(rowLine(ROWS[3] as ProviderLevelRow)).toBe("Needs 40 min · Note shows 25 min");
    expect(rowLine({ element: "time", needed: null, shown: 25, met: null, quotes: [] })).toBe("Note shows 25 min");
  });

  it("lists every element with Met or Short and its quotes, and no verdict or money", () => {
    render(<LevelRows rows={ROWS} />);
    const panel = screen.getByRole("region", { name: "What the billed level needs and what the note shows" });
    expect(within(panel).getAllByRole("heading").map((heading) => heading.textContent)).toEqual([
      "Number and Complexity of Problems Addressed",
      "Amount and/or Complexity of Data to be Reviewed and Analyzed",
      "Risk of Complications and/or Morbidity or Mortality of Patient Management",
      "Time",
    ]);
    expect(within(panel).getAllByText("Short")).toHaveLength(3);
    expect(within(panel).getByText("Met")).toBeInTheDocument();
    expect(within(panel).getByText("“Hypertension above goal”")).toBeInTheDocument();
    expect(panel.textContent).not.toMatch(/upcoded|downcoded|billed higher|\$|audit/i);
  });
});
