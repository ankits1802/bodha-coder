import { describe, expect, it } from "vitest";
import { CATALOG, CODING_SERVICE, COMPLETE_SERVICE, ENTERPRISE_SERVICE } from "@/components/shared/plan-cards/__tests__/planFixtures";
import { checkoutTiers, moveTarget } from "../chooserModel";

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
