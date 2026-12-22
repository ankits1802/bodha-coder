import { describe, expect, it } from "vitest";
import { momentLabel } from "../billingRows";

describe("when a visit was approved", () => {
  it("gives the time alone on the practice's own day", () => {
    const clock = { today: "2026-11-26", timeZone: "America/Chicago" };
    expect(momentLabel("2026-11-27T04:30:00Z", clock)).toBe("22:30");
  });

  it("gives the practice's day and time for any other day", () => {
    const clock = { today: "2026-11-27", timeZone: "America/Chicago" };
    expect(momentLabel("2026-11-27T04:30:00Z", clock)).toBe("26 Nov, 22:30");
  });
});
