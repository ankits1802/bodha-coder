import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { NoteDocumentation } from "@/lib/api/types";
import { AuditSection } from "../components/AuditSection";
import { auditScore, codingLines, documentationFlag, flaggedLines, passing, requiredLines } from "../auditView";
import { reviewGroups } from "../reviewList";
import { finding, noteDetail } from "./fixtures";

const AUDIT = {
  auditSummary: "Assessment and plan are thin.",
  overallComplianceScore: 62,
  requiredElements: [
    { element: "Chief complaint", present: true, location: null, deficiency: null },
    { element: "History of present illness", present: true, location: null, deficiency: "Limited" },
    { element: "Plan for each problem", present: false, location: null, deficiency: "Missing for hypertension" },
    { element: "Review of systems", present: true, location: null, deficiency: null },
    { element: "Physical examination", present: true, location: null, deficiency: null },
  ],
  codingCompliance: [
    { check: "Code support", status: "Pass", finding: "" },
    { check: "Specificity", status: "Warning", finding: "E78.5 is unspecified" },
  ],
  cmsCDICompliance: [{ standard: "Date", compliant: true, note: "" }],
};
const DOCUMENTATION: NoteDocumentation = {
  ros: { sentences: 1, minimal: true },
  exam: { systems: ["Cardiovascular", "Respiratory"], count: 2, vitals_only: ["cardiovascular"] },
};
const CRITICAL = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, severity: "Critical", title: "Visit level above the documentation", reasoning: "Code 99213." });
const MEDIUM = finding({ kind: "audit_risk", key: "risk-2", action: "info", code_before: null, severity: "Medium", title: "HPI lacks onset", reasoning: "Add onset." });

function renderSection(lane = "coder", documentation: NoteDocumentation | null = null) {
  const detail = noteDetail([MEDIUM, CRITICAL], { note: { lane } as never, analysis: { status: "succeeded", audit: AUDIT } as never, documentation });
  render(<AuditSection detail={detail} groups={reviewGroups(detail)} />);
  return userEvent.setup();
}

function requiredRows(): HTMLElement[] {
  return within(screen.getByRole("list", { name: "Required elements" })).getAllByRole("listitem");
}

describe("the audit checklist as lines", () => {
  it("ticks each required element that is present and counts them", () => {
    const lines = requiredLines(AUDIT as never);
    expect(lines.map((line) => [line.label, line.state, line.note])).toEqual([
      ["Chief complaint", "pass", null],
      ["History of present illness", "pass", "Limited"],
      ["Plan for each problem", "fail", "Missing for hypertension"],
      ["Review of systems", "pass", null],
      ["Physical examination", "pass", null],
    ]);
    expect(passing(lines)).toBe(4);
    expect(codingLines(AUDIT as never).map((line) => line.state)).toEqual(["pass", "warn"]);
    expect(auditScore(noteDetail([], { analysis: { audit: { overallComplianceScore: 104.2 } } as never }))).toBe(100);
    expect(auditScore(noteDetail([]))).toBeNull();
  });

  it("notes a one-line review of systems and how many systems the exam covers, by element name in any case", () => {
    expect(documentationFlag("Review of systems", DOCUMENTATION)).toBe("ROS minimal · one line");
    expect(documentationFlag("REVIEW OF SYSTEMS (ROS)", DOCUMENTATION)).toBe("ROS minimal · one line");
    expect(documentationFlag("Physical examination", DOCUMENTATION)).toBe("Exam: 2 systems · cardiovascular is vitals only");
    expect(documentationFlag("physical exam", DOCUMENTATION)).toBe("Exam: 2 systems · cardiovascular is vitals only");
    expect(documentationFlag("Chief complaint", DOCUMENTATION)).toBeNull();
  });

  it("says nothing of a full review of systems, counts one system in the singular and notes nothing without the reading", () => {
    const fuller: NoteDocumentation = { ros: { sentences: 4, minimal: false }, exam: { systems: ["Skin"], count: 1, vitals_only: [] } };
    expect(documentationFlag("Review of systems", fuller)).toBeNull();
    expect(documentationFlag("Physical examination", fuller)).toBe("Exam: 1 system");
    expect(documentationFlag("Review of systems", { ros: null, exam: null })).toBeNull();
    expect(documentationFlag("Physical examination", { ros: null, exam: null })).toBeNull();
    expect(documentationFlag("Review of systems", null)).toBeNull();
  });

  it("keeps each flagged line's state, so the count of required elements does not change", () => {
    const lines = flaggedLines(requiredLines(AUDIT as never), DOCUMENTATION);
    expect(lines.map((line) => [line.state, line.flag])).toEqual([
      ["pass", null],
      ["pass", null],
      ["fail", null],
      ["pass", "ROS minimal · one line"],
      ["pass", "Exam: 2 systems · cardiovascular is vitals only"],
    ]);
    expect(passing(lines)).toBe(4);
  });
});

describe("Audit readiness on the overview", () => {
  it("is a section of its own with its heading, the score as a ring, the highest risk and the required elements with ticks and crosses", () => {
    renderSection();
    const section = screen.getByRole("region", { name: "Audit readiness" });
    expect(section).toHaveAttribute("id", "audit-readiness");
    expect(within(section).getByRole("heading", { level: 2, name: "Audit readiness" })).toHaveClass("text-heading-accent", "font-bold");
    expect(screen.getByRole("img", { name: "Audit readiness 62 of 100" })).toBeInTheDocument();
    expect(screen.getByText("Critical risk · 2")).toBeInTheDocument();
    expect(screen.getByText("2 findings · 4 of 5 required elements")).toBeInTheDocument();
    expect(screen.getByText("Assessment and plan are thin.")).toBeInTheDocument();
    expect(requiredRows()[0]).toHaveTextContent("Chief complaint, Pass");
    expect(requiredRows()[2]).toHaveTextContent("Plan for each problem, Not metMissing for hypertension");
    expect(screen.getByRole("heading", { level: 3, name: "Required elements" })).toHaveClass("font-semibold", "text-label");
  });

  it("shows the review of systems and exam notes on their rows when the reading has them, and nothing more without", () => {
    renderSection("coder", DOCUMENTATION);
    expect(requiredRows()[3]).toHaveTextContent("Review of systems, PassROS minimal · one line");
    expect(requiredRows()[4]).toHaveTextContent("Physical examination, PassExam: 2 systems · cardiovascular is vitals only");
    expect(screen.getByText("2 findings · 4 of 5 required elements")).toBeInTheDocument();
  });

  it("adds no note to the rows when the documentation is not read", () => {
    renderSection();
    expect(requiredRows()[3]).toHaveTextContent(/^Review of systems, Pass$/);
    expect(requiredRows()[4]).toHaveTextContent(/^Physical examination, Pass$/);
  });

  it("lists findings and risk areas by severity, each folded until opened", async () => {
    const user = renderSection();
    const rows = screen.getAllByRole("button", { name: /Visit level above the documentation|HPI lacks onset/ });
    expect(rows.map((row) => row.textContent)).toEqual(["Visit level above the documentation Critical risk", "HPI lacks onset Medium risk"]);
    expect(rows[0]).toHaveAttribute("aria-expanded", "false");
    await user.click(rows[1] as HTMLElement);
    expect(screen.getByText("Add onset.")).toBeInTheDocument();
  });

  it("opens a critical risk that holds the note while compliance has it", () => {
    renderSection("compliance");
    const critical = screen.getByRole("button", { name: /Visit level above the documentation/ });
    expect(critical).toHaveAttribute("aria-expanded", "true");
    expect(critical).toHaveTextContent("Needs decision");
  });

  it("folds the coding checks and CMS documentation with how many pass", async () => {
    const user = renderSection();
    const checks = screen.getByRole("button", { name: /^Coding checks/ });
    expect(checks).toHaveTextContent("1 of 2 pass");
    expect(screen.getByRole("button", { name: /^CMS documentation/ })).toHaveTextContent("1 of 1 meet");
    await user.click(checks);
    expect(screen.getByText("E78.5 is unspecified")).toBeInTheDocument();
  });

  it("is not there when the reading has no audit", () => {
    const detail = noteDetail([]);
    render(<AuditSection detail={detail} groups={reviewGroups(detail)} />);
    expect(screen.queryByRole("region", { name: "Audit readiness" })).not.toBeInTheDocument();
  });
});
