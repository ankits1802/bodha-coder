import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { VisitLevelShares } from "@/lib/api/types";
import { ProviderShares } from "../components/ProviderShares";
import { chosenValue, quarterLabel, quarterOf, recentQuarters } from "../visitLevelPeriods";

const SHARES: VisitLevelShares = {
  period: "quarter",
  value: "2026-Q4",
  code: "99310",
  threshold: 6,
  practice: { visits: 1000, coded: 180, share: 0.18 },
  providers: [
    {
      provider_id: "p1",
      provider_name: "Rena Ortiz",
      visits: 2412,
      coded: 1471,
      share: 0.61,
      standing: "far_above",
      months: [{ month: "2026-10", visits: 800, coded: 480, share: 0.6 }],
    },
    { provider_id: "p2", provider_name: "Lee Park", visits: 940, coded: 113, share: 0.12, standing: "in_range", months: [] },
  ],
  seen_often: [],
};

describe("visit level periods", () => {
  it("names quarters and lists the recent ones newest first", () => {
    expect(quarterOf("2026-11")).toBe("2026-Q4");
    expect(quarterOf("2026-01")).toBe("2026-Q1");
    expect(quarterLabel("2026-Q4")).toBe("Q4 2026");
    expect(recentQuarters("2026-12-13").slice(0, 5)).toEqual(["2026-Q4", "2026-Q3", "2026-Q2", "2026-Q1", "2025-Q4"]);
    expect(chosenValue("2025-Q4", ["2026-Q4", "2025-Q4"])).toBe("2025-Q4");
    expect(chosenValue("1999-Q1", ["2026-Q4", "2025-Q4"])).toBe("2026-Q4");
  });
});

describe("99310 share by provider", () => {
  it("ranks each provider's share against the practice and opens a provider to its months", async () => {
    render(<ProviderShares shares={SHARES} period="Q4 2026" />);

    const panel = screen.getByRole("region", { name: "99310 Share · Q4 2026" });
    expect(panel).toHaveTextContent("Practice 18%");
    const ortiz = within(panel).getByRole("button", { name: /Rena Ortiz/ });
    expect(ortiz).toHaveTextContent("61%");
    expect(ortiz).toHaveTextContent("Above practice");
    expect(within(panel).getByRole("button", { name: /Lee Park/ })).toHaveTextContent("In range");

    await userEvent.click(ortiz);
    expect(ortiz).toHaveAttribute("aria-expanded", "true");
    expect(within(panel).getByRole("list", { name: "Months" })).toHaveTextContent("October 2026");
  });
});
