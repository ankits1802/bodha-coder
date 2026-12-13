import { describe, expect, it } from "vitest";
import { CATALOG, CODING_SERVICE, COMPLETE_SERVICE, ENTERPRISE_SERVICE } from "@/components/shared/plan-cards/__tests__/planFixtures";
import { checkoutTiers, moveTarget, standingLine } from "../chooserModel";

describe("the tiers a practice can check out", () => {
  it("offers a practice on Coding its own tier first and Complete beside it", () => {
    expect(checkoutTiers(CATALOG, CODING_SERVICE)).toEqual(["coding", "complete"]);
  });

  it("offers a practice on Complete, and an organization, Complete alone", () => {
    expect(checkoutTiers(CATALOG, COMPLETE_SERVICE)).toEqual(["complete"]);
    expect(checkoutTiers(CATALOG, null)).toEqual(["complete"]);
  });

  it("keeps a practice whose rate Bodha arranged on the tier of that rate", () => {
    expect(checkoutTiers(CATALOG, ENTERPRISE_SERVICE)).toEqual(["complete"]);
    expect(checkoutTiers(CATALOG, { ...CODING_SERVICE, rate_cents: 15, custom_rate: true })).toEqual(["coding"]);
  });

  it("offers only a subscriber on Coding a move, and the move is to Complete", () => {
    expect(moveTarget(CATALOG, CODING_SERVICE)).toBe("complete");
    expect(moveTarget(CATALOG, COMPLETE_SERVICE)).toBeNull();
    expect(moveTarget(CATALOG, ENTERPRISE_SERVICE)).toBeNull();
  });
});

describe("the plan's standing line", () => {
  it("says the standing and its day in one line, so no tile has to hold a long date", () => {
    expect(standingLine({ standing: "ended", renews_on: "2026-12-12" })).toBe("Ended 12 Dec 2026");
    expect(standingLine({ standing: "trial", renews_on: "2026-12-27" }, "14 days left")).toBe("Trial · ends 27 Dec 2026 · 14 days left");
    expect(standingLine({ standing: "active", renews_on: "2027-03-13" })).toBe("Active · renews 13 Mar 2027");
    expect(standingLine({ standing: "past_due", renews_on: "2026-12-20" })).toBe("Payment due · access until 20 Dec 2026");
    expect(standingLine({ standing: "managed", renews_on: null })).toBe("Active");
  });
});
