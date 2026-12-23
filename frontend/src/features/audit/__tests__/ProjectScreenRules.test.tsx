import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { forgetRemote } from "@/hooks/remoteCache";
import { getAuditNoteFolders, getAuditNotes, getAuditProject, getAuditProjectReview, getProjectRules } from "@/lib/api/audits";
import { ApiError } from "@/lib/api/errors";
import type { AuditProjectDetail } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { ProjectScreen } from "../ProjectScreen";
import { COMPLIANCE_USER, PROJECT } from "./auditFixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/audit/project-1",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/audits", () => ({
  getAuditProject: vi.fn(),
  getAuditProjectReview: vi.fn(),
  getAuditNotes: vi.fn(),
  getAuditNoteFolders: vi.fn(),
  getProjectRules: vi.fn(),
  closeAuditProject: vi.fn(),
  downloadAuditReport: vi.fn(),
  importCoderLevels: vi.fn(),
}));

const DETAIL: AuditProjectDetail = {
  ...PROJECT,
  state: "ready",
  figures: { ...PROJECT.figures, read: 9840, unread: 0, failed: 0 },
  minutes_left: 0,
  codes: ["99310"],
  failures: [],
  outside_codes: 0,
  flags: { threshold: 6, patients: 0, seen_often: [], share: null },
};
const RULE = { id: "rule-1", kind: "custom" as const, params: { question: "Does the physical exam cover fewer than three body systems?", codes: [] }, source: "Flag thin exams.", status: "approved" as const, hits: 12, unchecked: 0, part_of: [], practice_rule_id: null, preset_rule: null };
const never = () => new Promise<never>(() => undefined);

describe("a project whose rules could not load", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: COMPLIANCE_USER });
    vi.mocked(getAuditProject).mockResolvedValue(DETAIL);
    vi.mocked(getAuditProjectReview).mockImplementation(never);
    vi.mocked(getAuditNotes).mockImplementation(never);
    vi.mocked(getAuditNoteFolders).mockImplementation(never);
  });

  afterEach(() => {
    clearSession();
    forgetRemote("audit:project-1");
    forgetRemote("audit-rules:project-1:0");
    vi.mocked(getProjectRules).mockReset();
  });

  it("says the rules failed with Try again instead of showing no rules, and keeps the rest of the project", async () => {
    vi.mocked(getProjectRules).mockRejectedValueOnce(new ApiError(500, "server_error", "Something went wrong.")).mockResolvedValue({ rules: [RULE], approved: 1, proposed: 0, pending: false });
    render(<ProjectScreen projectId="project-1" />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Rules could not load");
    expect(screen.getByRole("heading", { level: 1, name: "Two-year chart review" })).toBeInTheDocument();
    expect(screen.queryAllByText("Does the physical exam cover fewer than three body systems?")).toEqual([]);

    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));

    expect((await screen.findAllByText("Does the physical exam cover fewer than three body systems?")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Rules could not load")).not.toBeInTheDocument();
  });
});
