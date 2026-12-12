import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { NoteDetail } from "@/lib/api/types";
import { AuditLine } from "../components/AuditLine";
import { reviewPermissions, withAuditLimits } from "../permissions";

const PROJECT = { id: "project-1", name: "Two-year chart review" };

function detail(project: typeof PROJECT | null): NoteDetail {
  return { note: { status: "ready", lane: null, project }, findings: [], requests: [], analysis: {} } as unknown as NoteDetail;
}

describe("a note read for a bulk audit", () => {
  it("can be decided but never asked about, approved, flagged or sent to compliance", () => {
    const audited = detail(PROJECT);
    const limited = withAuditLimits(reviewPermissions("admin", audited), audited);

    expect(limited).toMatchObject({ decide: true, ask: false, askAgain: false, approve: false, flag: false, compliance: false });
    expect(withAuditLimits(reviewPermissions("admin", detail(null)), detail(null))).toMatchObject({ ask: true, approve: true });
  });

  it("says the provider is not contacted and links to its project", () => {
    render(<AuditLine project={PROJECT} />);
    expect(screen.getByText("Provider not contacted")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Two-year chart review" })).toHaveAttribute("href", "/audit/project-1");
  });
});
