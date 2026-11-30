import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ServiceUsageGrid } from "../ServiceUsageGrid";

describe("ServiceUsageGrid", () => {
  it("shows the tier, the rate with the tier rate it replaces, this month's charts and the amount", () => {
    render(
      <ServiceUsageGrid
        usage={{ tier: "queries", rate_cents: 40, default_rate_cents: 50, custom_rate: true, month: "2026-11", charts: 120, amount_cents: 4800 }}
      />,
    );

    const grid = screen.getByRole("region", { name: "Service tier" });
    expect(grid).toHaveTextContent("Coding and questions");
    expect(grid).toHaveTextContent("$0.40");
    expect(grid).toHaveTextContent("Tier rate $0.50");
    expect(grid).toHaveTextContent("Charts read in November 2026");
    expect(grid).toHaveTextContent("120");
    expect(grid).toHaveTextContent("$48.00");
  });

  it("names no tier rate when the practice pays the tier rate", () => {
    render(
      <ServiceUsageGrid
        usage={{ tier: "complete", rate_cents: 75, default_rate_cents: 75, custom_rate: false, month: "2026-11", charts: 0, amount_cents: 0 }}
      />,
    );

    expect(screen.queryByText(/Tier rate/)).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Service tier" })).toHaveTextContent("$0.00");
  });
});
