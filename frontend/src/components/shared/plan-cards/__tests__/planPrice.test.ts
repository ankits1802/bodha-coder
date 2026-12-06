import { describe, expect, it } from "vitest";
import { cardPrice, limitLines, listedPlans, tierLines, tierPrice } from "../planPrice";
import { CATALOG, CODING_TIER, COMPLETE_TIER, ENTERPRISE_TERMS, TRIAL_TERMS } from "./planFixtures";

describe("plan card prices", () => {
  it("prices each tier per chart, or at a rate arranged with Bodha", () => {
    expect(tierPrice(CODING_TIER)).toEqual({ amount: "$0.20", unit: "per chart" });
    expect(tierPrice(COMPLETE_TIER)).toEqual({ amount: "$0.50", unit: "per chart" });
    expect(tierPrice(COMPLETE_TIER, 30)).toEqual({ amount: "$0.30", unit: "per chart" });
  });

  it("lists what each tier checks", () => {
    expect(tierLines(CODING_TIER)).toEqual(["Audit risk", "Visit level (E/M)", "Diagnoses (ICD-10)"]);
    expect(tierLines(COMPLETE_TIER)).toContain("Risk adjustment (HCC)");
  });

  it("shows the trial as free for its length and enterprise at a rate arranged with Bodha, with no number", () => {
    expect(cardPrice(TRIAL_TERMS, 14)).toEqual({ amount: "Free", unit: "for 14 days" });
    expect(cardPrice(ENTERPRISE_TERMS, 14)).toEqual({ amount: "Custom", unit: "rate arranged with Bodha" });
  });

  it("lists the trial's limits, unlimited where a plan has none, and keeps the per-chart plan for its tiers", () => {
    expect(limitLines(TRIAL_TERMS)).toEqual(["Up to 5 users", "Up to 2 providers", "Every feature included"]);
    expect(limitLines(ENTERPRISE_TERMS)).toEqual(["Unlimited users", "Unlimited providers", "Every feature included"]);
    expect(listedPlans(CATALOG.plans).map((plan) => plan.key)).toEqual(["trial", "enterprise"]);
  });
});
