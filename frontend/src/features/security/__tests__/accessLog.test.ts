import { describe, expect, it } from "vitest";
import { accessLogFilters, filterChanges } from "../accessLog";

function reader(params: Record<string, string>): (name: string) => string | null {
  return (name) => params[name] ?? null;
}

describe("access log filters", () => {
  it("reads the days, person, action and note from the address, and a patient only from what was typed", () => {
    const address = reader({ start: "2026-11-01", end: "2026-11-27", user: "u1", action: "opened note", note: " n1 ", patient: "Reyes", born: "1959-03-02" });
    expect(accessLogFilters(address, "2026-11-28")).toEqual({
      start: "2026-11-01",
      end: "2026-11-27",
      user_id: "u1",
      action: "opened note",
      note_id: "n1",
      patient: null,
      birth_date: null,
    });
    expect(accessLogFilters(reader({}), "2026-11-28", { patient: "Reyes", birth_date: "1959-03-02" })).toEqual({
      start: "2026-11-28",
      end: "2026-11-28",
      user_id: null,
      action: null,
      note_id: null,
      patient: "Reyes",
      birth_date: "1959-03-02",
    });
  });

  it("never sends an end before the start or a day it cannot read", () => {
    const filters = accessLogFilters(reader({ start: "2026-11-20", end: "2026-11-02" }), "2026-11-28");
    expect([filters.start, filters.end]).toEqual(["2026-11-20", "2026-11-20"]);
  });

  it("writes only the days, person, action and note back to the address, and starts again from the first page", () => {
    expect(filterChanges({ patient: "  Reyes ", note_id: "", birth_date: "1959-03-02", action: " opened note " })).toEqual({
      note: null,
      action: "opened note",
      offset: null,
    });
  });
});
