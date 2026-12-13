import { describe, expect, it } from "vitest";
import { LAKESIDE as PRACTICE } from "../practice/__tests__/practiceFixtures";
import { attentionItems } from "../overview/overviewModel";
import { countPractices } from "../practices/practiceFilters";
import { daysLeft, isEndingSoon, practiceStatusView, practiceToday, renewalLine } from "../practiceStatus";

const LAKESIDE = { status: "trial" as const, plan_ended: false, renews_on: "2026-12-11", time_zone: "America/Chicago" };
const EVENING_IN_CHICAGO = new Date("2026-11-27T20:32:00Z");
const LAST_DAY = { ...PRACTICE, status: "active" as const, renews_on: "2026-12-12", plan_ended: false };
const DAY_AFTER = { ...LAST_DAY, plan_ended: true };
const NOON_IN_CHICAGO_ON_THE_12TH = new Date("2026-12-12T18:00:00Z");
const NOON_IN_CHICAGO_ON_THE_13TH = new Date("2026-12-13T18:00:00Z");

describe("days left on a plan", () => {
  it("counts from the practice's own calendar day, as the plan banner does, wherever HQ sits", () => {
    expect(practiceToday(LAKESIDE, EVENING_IN_CHICAGO)).toBe("2026-11-27");
    expect(daysLeft(LAKESIDE, practiceToday(LAKESIDE, EVENING_IN_CHICAGO))).toBe(14);
    const kolkata = { ...LAKESIDE, time_zone: "Asia/Kolkata" };
    expect(daysLeft(kolkata, practiceToday(kolkata, EVENING_IN_CHICAGO))).toBe(13);
  });

  it("has nothing to count without a renewal date, and calls fourteen days ending soon", () => {
    expect(daysLeft({ ...LAKESIDE, renews_on: null }, "2026-11-27")).toBeNull();
    expect(isEndingSoon(LAKESIDE, "2026-11-27")).toBe(true);
    expect(isEndingSoon(LAKESIDE, "2026-11-26")).toBe(false);
  });
});

describe("a plan on its renewal day and the day after", () => {
  it("is still ending soon on the renewal day itself, in the practice's zone", () => {
    const today = practiceToday(LAST_DAY, NOON_IN_CHICAGO_ON_THE_12TH);
    expect(today).toBe("2026-12-12");
    expect(practiceStatusView(LAST_DAY, today)).toEqual({ tone: "warn", label: "Ending soon" });
    expect(renewalLine(LAST_DAY, today)).toBe("Ends 12 Dec 2026");
    expect(attentionItems([LAST_DAY], NOON_IN_CHICAGO_ON_THE_12TH).map((item) => item.reason)).toEqual(["Plan ends today"]);
    expect(countPractices([LAST_DAY], "ending", NOON_IN_CHICAGO_ON_THE_12TH)).toBe(1);
    expect(countPractices([LAST_DAY], "ended", NOON_IN_CHICAGO_ON_THE_12TH)).toBe(0);
  });

  it("has ended the day after, everywhere HQ shows it, as the server and the practice's plan page say", () => {
    const today = practiceToday(DAY_AFTER, NOON_IN_CHICAGO_ON_THE_13TH);
    expect(practiceStatusView(DAY_AFTER, today)).toEqual({ tone: "bad", label: "Ended" });
    expect(renewalLine(DAY_AFTER, today)).toBe("Ended 12 Dec 2026");
    expect(attentionItems([DAY_AFTER], NOON_IN_CHICAGO_ON_THE_13TH)).toEqual([
      { practice: DAY_AFTER, tone: "bad", reason: "Plan ended 12 Dec 2026" },
    ]);
    expect(countPractices([DAY_AFTER], "ended", NOON_IN_CHICAGO_ON_THE_13TH)).toBe(1);
    expect(countPractices([DAY_AFTER], "ending", NOON_IN_CHICAGO_ON_THE_13TH)).toBe(0);
    expect(countPractices([DAY_AFTER], "live", NOON_IN_CHICAGO_ON_THE_13TH)).toBe(0);
    expect(countPractices([DAY_AFTER], "active", NOON_IN_CHICAGO_ON_THE_13TH)).toBe(0);
  });
});
