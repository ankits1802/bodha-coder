import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { NoteDocumentation } from "@/lib/api/types";
import { AuditSection } from "../components/AuditSection";
import { reviewGroups } from "../reviewList";
import { AUDIT, DOCUMENTATION, FULL, NO_SYSTEM } from "./auditFixtures";
import { finding, noteDetail } from "./fixtures";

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
    expect(requiredRows()[3]).toHaveTextContent("Review of systems, PassROS minimal · 0 systems");
    expect(requiredRows()[4]).toHaveTextContent("Physical examination, PassExam: 2 systems · cardiovascular is vitals only");
    expect(screen.getByText("2 findings · 4 of 5 required elements")).toBeInTheDocument();
  });

  it("adds no note to the rows when the documentation is not read", () => {
    renderSection();
    expect(requiredRows()[3]).toHaveTextContent(/^Review of systems, Pass$/);
    expect(requiredRows()[4]).toHaveTextContent(/^Physical examination, Pass$/);
  });

  it("adds no note beside a ticked review of systems and physical examination that the reading found full", () => {
    renderSection("coder", FULL);
    expect(requiredRows()[3]).toHaveTextContent(/^Review of systems, Pass$/);
    expect(requiredRows()[4]).toHaveTextContent(/^Physical examination, Pass$/);
  });

  it("adds no exam note beside a ticked physical examination whose exam names no system", () => {
    renderSection("coder", NO_SYSTEM);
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
