import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { COMPLIANCE_USER } from "@/features/audit/__tests__/auditFixtures";
import { CODER } from "@/features/queue/__tests__/fixtures";
import type { NoteDetail, NoteProject } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { approveLabel } from "../components/ClaimActions";
import { AuditLine } from "../components/AuditLine";
import { headingStatus } from "../components/NoteHeading";
import { StatusBanner } from "../components/StatusBanner";
import { reviewPermissions, withAuditLimits } from "../permissions";
import { providerStepLine } from "../providerStep";

const PROJECT: NoteProject = { id: "project-1", name: "Two-year chart review", verdict: null };
const VERDICT = { code: "99309", codes: ["99309", "I10"], reason: "approved" as const, by: "Casey Coder", at: "2026-12-12T10:00:00Z" };

function detail(project: NoteProject | null, status = "ready"): NoteDetail {
  const note = { status, lane: "approve", level_group: "billed_higher", project, provider: { reachable: true }, voided: null, returned: null };
  const findings = [{ kind: "em", code_before: "99310", code_after: "99309", choice: "accept" }];
  return { note, findings, requests: [], analysis: {} } as unknown as NoteDetail;
}

describe("a note read for a bulk audit", () => {
  afterEach(() => clearSession());

  it("goes through the regular review but is never asked about", () => {
    const audited = detail(PROJECT);
    const limited = withAuditLimits(reviewPermissions("admin", audited), audited);

    expect(limited).toMatchObject({ decide: true, approve: true, flag: true, ask: false, askAgain: false });
    expect(withAuditLimits(reviewPermissions("admin", detail(null)), detail(null))).toMatchObject({ ask: true, approve: true });
  });

  it("reads Confirm audit level with the code instead of Approve", () => {
    expect(approveLabel(detail(PROJECT), "99309")).toBe("Confirm audit level 99309");
    expect(approveLabel(detail(null), "99309")).toBe("Approve 99309");
  });

  it("never promises to ask the provider", () => {
    const practice = { ask_lower_acceptance: true, ask_raise_approval: true };
    expect(providerStepLine(detail(PROJECT), practice)).toBeNull();
    expect(providerStepLine(detail(null), practice)).not.toBeNull();
  });

  it("can be reopened once audited and says once, in the header, the audited level and who confirmed it", () => {
    const audited = detail({ ...PROJECT, verdict: VERDICT }, "audited");
    expect(withAuditLimits(reviewPermissions("coder", audited), audited).reopen).toBe(true);
    expect(headingStatus(audited.note, null)).toEqual({ tone: "ok", label: "Audited at 99309 by Casey Coder" });
    const { container } = render(
      <StatusBanner note={audited.note} reason={null} onRetry={null} retryPending={false} canRestore={false} onRestored={() => undefined} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("links compliance and a coder, who run bulk audits, to the project", () => {
    for (const user of [COMPLIANCE_USER, CODER]) {
      setSession({ access_token: "token", user });
      const { unmount } = render(<AuditLine project={PROJECT} />);
      expect(screen.getByText("Provider not contacted")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Two-year chart review" })).toHaveAttribute("href", "/audit/project-1");
      unmount();
    }
  });

  it("names the project without a link for a CDI specialist or a biller, who cannot open it", () => {
    for (const role of ["cdi", "biller"] as const) {
      setSession({ access_token: "token", user: { ...CODER, role } });
      const { unmount } = render(<AuditLine project={PROJECT} />);
      expect(screen.getByText("Two-year chart review")).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Two-year chart review" })).toBeNull();
      unmount();
    }
  });
});
