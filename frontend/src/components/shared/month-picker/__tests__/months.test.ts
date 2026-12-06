import { describe, expect, it } from "vitest";
import { chosenMonth, monthLabel, monthsWith, recentMonths } from "../months";

describe("the months a monthly report can show", () => {
  it("lists the current month first and goes back three years, across the turn of the year", () => {
    const months = recentMonths("2026-02-28");
    expect(months).toHaveLength(36);
    expect(months.slice(0, 4)).toEqual(["2026-02", "2026-01", "2025-12", "2025-11"]);
    expect(months[12]).toBe("2025-02");
    expect(months[35]).toBe("2023-03");
  });

  it("keeps a chosen month in the list or before it, and falls back to this month for a later or malformed one", () => {
    const months = ["2026-11", "2026-10"];
    expect(chosenMonth("2026-10", months)).toBe("2026-10");
    expect(chosenMonth("2019-01", months)).toBe("2019-01");
    expect(chosenMonth("2026-12", months)).toBe("2026-11");
    expect(chosenMonth("2026-13", months)).toBe("2026-11");
    expect(chosenMonth("2026-00", months)).toBe("2026-11");
    expect(chosenMonth("2026-1", months)).toBe("2026-11");
    expect(chosenMonth(null, months)).toBe("2026-11");
  });

  it("adds a chosen month older than the list to its end, once", () => {
    const months = ["2026-11", "2026-10"];
    expect(monthsWith(months, "2019-01")).toEqual(["2026-11", "2026-10", "2019-01"]);
    expect(monthsWith(months, "2026-10")).toEqual(months);
    expect(monthsWith([], "")).toEqual([]);
  });

  it("names a month with its year", () => {
    expect(monthLabel("2026-10")).toBe("October 2026");
  });
});
