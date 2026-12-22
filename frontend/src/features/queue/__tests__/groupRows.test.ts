import { describe, expect, it } from "vitest";
import { groupLabel, groupRows } from "../groupRows";
import { ROW } from "./fixtures";

describe("grouping rows by due day", () => {
  it("uses the practice's day, whatever zone the computer is in", () => {
    const row = { ...ROW, due_at: "2026-11-27T04:00:00Z" };
    expect(groupRows([row], "America/Chicago").map((group) => group.dueDay)).toEqual(["2026-11-26"]);
    expect(groupRows([row], "Asia/Kolkata").map((group) => group.dueDay)).toEqual(["2026-11-27"]);
  });

  it("calls a note due on the practice's own day due today", () => {
    const [group] = groupRows([{ ...ROW, due_at: "2026-11-27T04:00:00Z" }], "America/Chicago");
    expect(group && groupLabel(group, "2026-11-26")).toContain("Due today");
  });
});
