import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ServiceUsage } from "@/lib/api/types";
import { ServiceUsageGrid } from "../ServiceUsageGrid";

const COMPLETE: ServiceUsage = {
  tier: "complete",
  rate_cents: 50,
  default_rate_cents: 50,
  custom_rate: false,
  enterprise: false,
  month: "2026-11",
  charts: 0,
  amount_cents: 0,
};

describe("ServiceUsageGrid", () => {
  it("names an arranged rate on Complete Enterprise, with the rate it replaces, this month's charts and the amount", () => {
    render(<ServiceUsageGrid usage={{ ...COMPLETE, rate_cents: 40, custom_rate: true, enterprise: true, charts: 120, amount_cents: 4800 }} />);

    const grid = screen.getByRole("region", { name: "Service tier" });
    expect(grid).toHaveTextContent("Enterprise");
    expect(grid).toHaveTextContent("$0.40");
    expect(grid).toHaveTextContent("Tier rate $0.50");
    expect(grid).toHaveTextContent("Charts read in November 2026");
    expect(grid).toHaveTextContent("120");
    expect(grid).toHaveTextContent("$48.00");
  });

  it("names no tier rate when the practice pays the tier rate", () => {
    render(<ServiceUsageGrid usage={COMPLETE} />);

    const grid = screen.getByRole("region", { name: "Service tier" });
    expect(screen.queryByText(/Tier rate/)).not.toBeInTheDocument();
    expect(grid).toHaveTextContent("Complete");
    expect(grid).toHaveTextContent("$0.00");
  });

  it("shows no amount for the charts of a trial, which nobody is billed for", () => {
    render(<ServiceUsageGrid usage={{ ...COMPLETE, charts: 12, amount_cents: 600 }} trial />);

    const grid = screen.getByRole("region", { name: "Service tier" });
    expect(grid).toHaveTextContent("Free in your trial");
    expect(grid).not.toHaveTextContent("$6.00");
  });

  it("keeps showing Coding at its own rate for a practice still on it", () => {
    render(<ServiceUsageGrid usage={{ ...COMPLETE, tier: "coding", rate_cents: 20, default_rate_cents: 20 }} />);

    const grid = screen.getByRole("region", { name: "Service tier" });
    expect(grid).toHaveTextContent("Coding");
    expect(grid).toHaveTextContent("$0.20");
  });
});
