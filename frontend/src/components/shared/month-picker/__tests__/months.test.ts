import { describe, expect, it } from "vitest";
import { chosenMonth, monthLabel, recentMonths } from "../months";

describe("the months a monthly report can show", () => {
  it("lists the current month first and goes back a year, across the turn of the year", () => {
    const months = recentMonths("2026-02-28");
    expect(months).toHaveLength(12);
    expect(months.slice(0, 4)).toEqual(["2026-02", "2026-01", "2025-12", "2025-11"]);
    expect(months[11]).toBe("2025-03");
  });

  it("keeps a chosen month only when it is one of the list", () => {
    const months = ["2026-11", "2026-10"];
    expect(chosenMonth("2026-10", months)).toBe("2026-10");
    expect(chosenMonth("2019-01", months)).toBe("2026-11");
    expect(chosenMonth(null, months)).toBe("2026-11");
  });

  it("names a month with its year", () => {
    expect(monthLabel("2026-10")).toBe("October 2026");
  });
});
