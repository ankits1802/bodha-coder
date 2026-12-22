import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SpendStats } from "../SpendStats";
import { NO_CALLS, NOVEMBER_SPEND } from "./spendFixtures";

const PRICED = { ...NOVEMBER_SPEND, totals: { ...NOVEMBER_SPEND.totals, unpriced_analyses: 0 }, unpriced_models: [] };

function costCell() {
  const totals = screen.getByRole("region", { name: "Spend in range" });
  return within(totals).getByText("Model cost").parentElement as HTMLElement;
}

describe("SpendStats", () => {
  it("names what reading one uploaded file cost under the model cost", () => {
    const one = { reads: 1, input_tokens: 3_000, output_tokens: 300, cost_usd: 0.01, unpriced_reads: 0 };
    render(<SpendStats report={{ ...PRICED, file_reads: one }} />);
    expect(within(costCell()).getByText("$0.01 more reading 1 uploaded file")).toBeInTheDocument();
  });

  it("counts many uploaded files with separators", () => {
    const many = { reads: 10_000, input_tokens: 30_000_000, output_tokens: 3_000_000, cost_usd: 24, unpriced_reads: 0 };
    render(<SpendStats report={{ ...PRICED, file_reads: many }} />);
    expect(within(costCell()).getByText("$24.00 more reading 10,000 uploaded files")).toBeInTheDocument();
  });

  it("names what drafting rules and re-reading evaluation cases cost under the model cost", () => {
    const drafts = { ...NO_CALLS, calls: 3, input_tokens: 6_000, output_tokens: 1_500, cost_usd: 0.02 };
    const evaluations = { ...NO_CALLS, calls: 1, input_tokens: 40_000, output_tokens: 4_000, cost_usd: 0.06 };
    render(<SpendStats report={{ ...PRICED, file_reads: { ...PRICED.file_reads, reads: 0 }, other_calls: { rule_drafts: drafts, evaluations, file_splits: { ...NO_CALLS, calls: 2, cost_usd: 0.04 } } }} />);
    expect(within(costCell()).getByText("$0.12 more on 3 rule drafts, 1 evaluation case, 2 file splits")).toBeInTheDocument();
  });

  it("adds no note when no file was read and every analysis has a price", () => {
    const none = { reads: 0, input_tokens: 0, output_tokens: 0, cost_usd: 0, unpriced_reads: 0 };
    render(<SpendStats report={{ ...PRICED, file_reads: none }} />);
    expect(within(costCell()).queryByText(/uploaded file/)).not.toBeInTheDocument();
    expect(within(costCell()).queryByText(/without a price/)).not.toBeInTheDocument();
  });
});
