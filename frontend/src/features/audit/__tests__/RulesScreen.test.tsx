import { render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QUESTION } from "@/components/shared/project-rules/__tests__/ruleFixtures";
import { READING_POLL_MS } from "@/hooks/useWhileReading";
import { getAuditProject, getProjectRules } from "@/lib/api/audits";
import { estimateRuleChecks, getRuleChecks } from "@/lib/api/ruleChecks";
import type { AuditProjectDetail, ProjectRule } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { RulesScreen } from "../RulesScreen";
import { COMPLIANCE_USER, PROJECT } from "./auditFixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/audit/project-1/rules",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/audits", () => ({
  getAuditProject: vi.fn(),
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
  includeProjectRule: vi.fn(),
  excludeProjectRule: vi.fn(),
}));
vi.mock("@/lib/api/ruleChecks", () => ({
  getRuleChecks: vi.fn(),
  estimateRuleChecks: vi.fn(),
  startRuleChecks: vi.fn(),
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
const BEFORE: ProjectRule = { ...QUESTION, status: "approved", hits: 0, unchecked: 2 };
const AFTER: ProjectRule = { ...BEFORE, hits: 1, unchecked: 0 };
const rulesOf = (rule: ProjectRule) => ({ rules: [rule], approved: 1, proposed: 0, pending: false });

beforeEach(() => {
  setSession({ access_token: "token", user: COMPLIANCE_USER });
  vi.mocked(getAuditProject).mockReset().mockResolvedValue(DETAIL);
  vi.mocked(getProjectRules).mockReset().mockResolvedValue(rulesOf(BEFORE));
  vi.mocked(getRuleChecks).mockReset().mockResolvedValue({ done: 0, total: 0 });
  vi.mocked(estimateRuleChecks).mockReset().mockResolvedValue({ notes: 0, cents: 0, rule_ids: [QUESTION.id] });
});

afterEach(() => {
  clearSession();
  vi.useRealTimers();
});

describe("the Rules page", () => {
  it("loads the rules' counts again when a check run ends", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(getRuleChecks).mockResolvedValue({ done: 1, total: 2 });
    render(<RulesScreen projectId="project-21" />);
    const own = await screen.findByRole("list", { name: "This audit's rules" });
    expect(await screen.findByRole("status")).toHaveTextContent("Checking 1 of 2");
    expect(within(own).getByText("0 notes")).toBeInTheDocument();
    expect(within(own).getByText("Not checked on 2 notes")).toBeInTheDocument();
    expect(getProjectRules).toHaveBeenCalledTimes(1);
    vi.mocked(getRuleChecks).mockResolvedValue({ done: 0, total: 0 });
    vi.mocked(getProjectRules).mockResolvedValue(rulesOf(AFTER));

    await vi.advanceTimersByTimeAsync(READING_POLL_MS);

    expect(await within(own).findByText("1 note")).toBeInTheDocument();
    expect(within(own).queryByText("Not checked on 2 notes")).toBeNull();
    expect(getProjectRules).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("offers no check and asks for no estimate on a closed project", async () => {
    vi.mocked(getAuditProject).mockResolvedValue({ ...DETAIL, status: "closed" });
    vi.mocked(estimateRuleChecks).mockResolvedValue({ notes: 3, cents: 5, rule_ids: [QUESTION.id] });
    render(<RulesScreen projectId="project-22" />);

    expect(await screen.findByRole("link", { name: DETAIL.name })).toBeInTheDocument();
    await screen.findByRole("list", { name: "This audit's rules" });

    expect(screen.queryByRole("button", { name: /^Check / })).toBeNull();
    expect(estimateRuleChecks).not.toHaveBeenCalled();
    expect(getRuleChecks).not.toHaveBeenCalled();
  });

  it("offers the check on an open project", async () => {
    vi.mocked(estimateRuleChecks).mockResolvedValue({ notes: 3, cents: 5, rule_ids: [QUESTION.id] });
    render(<RulesScreen projectId="project-23" />);

    expect(await screen.findByRole("button", { name: "Check 3 read notes · about $0.05" })).toBeInTheDocument();
    await waitFor(() => expect(estimateRuleChecks).toHaveBeenCalledWith("project-23"));
  });
});
