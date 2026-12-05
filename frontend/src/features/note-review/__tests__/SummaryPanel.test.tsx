import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SummaryPanel } from "../components/SummaryPanel";
import { finding, noteDetail } from "./fixtures";

const LOWERED = finding({ kind: "em", key: "em", action: "lower", code_before: "99309", code_after: "99308", reasoning: "Billed 99309; the note supports 99308 because the documented MDM is Low." });
const KEPT = finding({ kind: "em", key: "em", action: "keep", code_before: "99308", code_after: "99308" });
const CRITICAL = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, severity: "Critical", title: "No medical necessity" });
const MEDIUM = finding({ kind: "audit_risk", key: "risk-2", action: "info", code_before: null, severity: "Medium", title: "Thin history" });
const READ = { analysis: { status: "succeeded", cdi: { overallCDIScore: 68 } } as never };

describe("the note summary", () => {
  it("names the billed code and the code the note supports, with the highest audit risk and how many there are", () => {
    render(<SummaryPanel detail={noteDetail([LOWERED, CRITICAL, MEDIUM], READ)} />);
    expect(screen.getByRole("heading", { name: "Billed 99309, the note supports 99308" })).toBeInTheDocument();
    expect(screen.getByText("99309", { selector: "s" })).toBeInTheDocument();
    expect(screen.getByText("Critical · 2")).toBeInTheDocument();
  });

  it("shows the billed code alone when the note supports it, and the one risk without a count", () => {
    render(<SummaryPanel detail={noteDetail([KEPT, MEDIUM], READ)} />);
    expect(screen.getByRole("heading", { name: "Bill 99308" })).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
  });

  it("never tells the coder to bill a visit level Bodha could not confirm", () => {
    const unconfirmed = finding({ kind: "em", key: "em", action: "review", code_before: "99309", code_after: null, title: "Visit level could not be confirmed" });
    render(<SummaryPanel detail={noteDetail([unconfirmed], READ)} />);
    expect(screen.getByRole("heading", { name: "Billed 99309, the level could not be confirmed" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Bill 99309" })).not.toBeInTheDocument();
  });

  it("says None when the read found no audit risk", () => {
    render(<SummaryPanel detail={noteDetail([KEPT], READ)} />);
    expect(screen.getByText("None")).toBeInTheDocument();
  });
});
