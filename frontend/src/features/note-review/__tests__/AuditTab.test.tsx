import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuditTab } from "../components/AuditTab";
import { auditScore, codingLines, passing, requiredLines } from "../auditView";
import { reviewGroups } from "../reviewList";
import { finding, noteDetail } from "./fixtures";

const AUDIT = {
  auditSummary: "Assessment and plan are thin.",
  overallComplianceScore: 62,
  requiredElements: [
    { element: "Chief complaint", present: true, location: null, deficiency: null },
    { element: "History of present illness", present: true, location: null, deficiency: "Limited" },
    { element: "Plan for each problem", present: false, location: null, deficiency: "Missing for hypertension" },
  ],
  codingCompliance: [
    { check: "Code support", status: "Pass", finding: "" },
    { check: "Specificity", status: "Warning", finding: "E78.5 is unspecified" },
  ],
  cmsCDICompliance: [{ standard: "Date", compliant: true, note: "" }],
};
const CRITICAL = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, severity: "Critical", title: "Visit level above the documentation", reasoning: "Code 99213." });
const MEDIUM = finding({ kind: "audit_risk", key: "risk-2", action: "info", code_before: null, severity: "Medium", title: "HPI lacks onset", reasoning: "Add onset." });

function renderTab(lane = "coder") {
  const detail = noteDetail([MEDIUM, CRITICAL], { note: { lane } as never, analysis: { status: "succeeded", audit: AUDIT } as never });
  render(<AuditTab detail={detail} groups={reviewGroups(detail)} />);
  return userEvent.setup();
}

describe("the audit checklist as lines", () => {
  it("ticks each required element that is present and counts them", () => {
    const lines = requiredLines(AUDIT as never);
    expect(lines.map((line) => [line.label, line.state, line.note])).toEqual([
      ["Chief complaint", "pass", null],
      ["History of present illness", "pass", "Limited"],
      ["Plan for each problem", "fail", "Missing for hypertension"],
    ]);
    expect(passing(lines)).toBe(2);
    expect(codingLines(AUDIT as never).map((line) => line.state)).toEqual(["pass", "warn"]);
    expect(auditScore(noteDetail([], { analysis: { audit: { overallComplianceScore: 104.2 } } as never }))).toBe(100);
    expect(auditScore(noteDetail([]))).toBeNull();
  });
});

describe("the Audit readiness tab", () => {
  it("shows the score as a ring, the highest risk and the required elements with ticks and crosses", () => {
    renderTab();
    expect(screen.getByRole("img", { name: "Audit readiness 62 of 100" })).toBeInTheDocument();
    expect(screen.getByText("Critical risk · 2")).toBeInTheDocument();
    expect(screen.getByText("2 findings · 2 of 3 required elements")).toBeInTheDocument();
    expect(screen.getByText("Assessment and plan are thin.")).toBeInTheDocument();
    const required = within(screen.getByRole("list", { name: "Required elements" })).getAllByRole("listitem");
    expect(required[0]).toHaveTextContent("Chief complaint, Pass");
    expect(required[2]).toHaveTextContent("Plan for each problem, Not metMissing for hypertension");
  });

  it("lists findings and risk areas by severity, each folded until opened", async () => {
    const user = renderTab();
    const rows = screen.getAllByRole("button", { name: /Visit level above the documentation|HPI lacks onset/ });
    expect(rows.map((row) => row.textContent)).toEqual(["Visit level above the documentation Critical risk", "HPI lacks onset Medium risk"]);
    expect(rows[0]).toHaveAttribute("aria-expanded", "false");
    await user.click(rows[1] as HTMLElement);
    expect(screen.getByText("Add onset.")).toBeInTheDocument();
  });

  it("opens a critical risk that holds the note while compliance has it", () => {
    renderTab("compliance");
    const critical = screen.getByRole("button", { name: /Visit level above the documentation/ });
    expect(critical).toHaveAttribute("aria-expanded", "true");
    expect(critical).toHaveTextContent("Needs decision");
  });

  it("folds the coding checks and CMS documentation with how many pass", async () => {
    const user = renderTab();
    const checks = screen.getByRole("button", { name: /^Coding checks/ });
    expect(checks).toHaveTextContent("1 of 2 pass");
    expect(screen.getByRole("button", { name: /^CMS documentation/ })).toHaveTextContent("1 of 1 meet");
    await user.click(checks);
    expect(screen.getByText("E78.5 is unspecified")).toBeInTheDocument();
  });
});
