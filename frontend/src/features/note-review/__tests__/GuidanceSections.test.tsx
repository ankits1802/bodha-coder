import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { GuidanceSections } from "../components/GuidanceSections";
import { noteDetail } from "./fixtures";

const AUDIT = {
  auditSummary: "Assessment and plan are thin.",
  overallComplianceScore: 62,
  requiredElements: [{ element: "Date of service", present: false, note: null }],
  codingCompliance: [],
  cmsCDICompliance: [],
};
const DETAIL = noteDetail([], { analysis: { cdi: { summaryGuidance: null, codeLinkingOpportunities: [] }, audit: AUDIT } as never });

describe("audit guidance", () => {
  it("folds the audit checklist in the overview and opens it on request", async () => {
    const user = userEvent.setup();
    render(<GuidanceSections detail={DETAIL} checklistOpen={false} />);
    expect(screen.getByText("Assessment and plan are thin.")).toBeInTheDocument();
    expect(screen.queryByText("Date of service")).not.toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: "Audit checklist" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Date of service")).toBeInTheDocument();
  });

  it("shows the checklist open under the Guidance filter", () => {
    render(<GuidanceSections detail={DETAIL} checklistOpen />);
    expect(screen.queryByRole("button", { name: "Audit checklist" })).not.toBeInTheDocument();
    expect(screen.getByText("Date of service")).toBeInTheDocument();
  });
});
