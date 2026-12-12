import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ReadinessSummary } from "../components/ReadinessSummary";
import { DIABETES, LIPIDS } from "./cdiFixtures";
import { finding, noteDetail } from "./fixtures";

const AUDIT = {
  overallComplianceScore: 93.6,
  requiredElements: [{ element: "Provider signature", present: true, deficiency: null }],
  codingCompliance: [
    { check: "Visit level supported", status: "Pass", finding: "" },
    { check: "Modifier supported", status: "Pass", finding: "" },
    { check: "Diagnosis linked", status: "Warning", finding: "Check the link" },
  ],
};
const RISK = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, severity: "Medium", title: "Thin history" });

describe("audit readiness on the overview", () => {
  it("sums up the score with its highest risk, MEAT, required elements and coding checks, and opens the tab", async () => {
    const onOpen = vi.fn();
    const detail = noteDetail([DIABETES, LIPIDS, RISK], { analysis: { status: "succeeded", audit: AUDIT, cdi: {} } as never });
    render(<ReadinessSummary detail={detail} onOpen={onOpen} />);
    const grid = screen.getByRole("region", { name: "Audit readiness" });
    expect(within(grid).getByText("94")).toBeInTheDocument();
    expect(within(grid).getByText("Medium risk")).toBeInTheDocument();
    expect(within(grid).getByText("1 of 2")).toBeInTheDocument();
    expect(within(grid).getByText("1 condition not met")).toBeInTheDocument();
    expect(within(grid).getByText("1 of 1")).toBeInTheDocument();
    expect(within(grid).getByText("2 of 3")).toBeInTheDocument();
    expect(within(grid).getByText("All present")).toBeInTheDocument();
    expect(within(grid).getByText("1 to look at")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Open Audit readiness" }));
    expect(onOpen).toHaveBeenCalledOnce();
  });

  it("shows nothing before the note is read", () => {
    render(<ReadinessSummary detail={noteDetail([])} onOpen={vi.fn()} />);
    expect(screen.queryByRole("heading", { name: "Audit readiness" })).not.toBeInTheDocument();
  });
});
