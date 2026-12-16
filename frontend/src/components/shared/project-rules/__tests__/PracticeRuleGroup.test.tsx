import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { excludeProjectRule, getProjectRules, includeProjectRule } from "@/lib/api/audits";
import type { ProjectRule, ProjectRules } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { RulesEditor } from "../RulesEditor";
import { NO_RULES, QUESTION, ROS_QUESTION, SIGNATURE } from "./ruleFixtures";

vi.mock("@/lib/api/audits", () => ({
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
  includeProjectRule: vi.fn(),
  excludeProjectRule: vi.fn(),
}));

const EXAM_QUESTION = "Is the physical exam missing or not documented system by system?";
const PLAN_QUESTION = "Is the plan missing a follow-up for each problem?";
const CHECKED_COPY: ProjectRule = { ...QUESTION, id: "copy-1", practice_rule_id: "practice-1", status: "approved", hits: 4, unchecked: 3 };
const UNCHECKED_COPY: ProjectRule = { ...SIGNATURE, id: "copy-2", practice_rule_id: "practice-2", status: "excluded" };
const WAITING_COPY: ProjectRule = { ...QUESTION, id: "copy-3", practice_rule_id: "practice-3", params: { question: EXAM_QUESTION, codes: [] } };
const OWN: ProjectRule = { ...QUESTION, id: "own-1", params: { question: PLAN_QUESTION, codes: ["99213"] } };
const WITH_COPIES: ProjectRules = { rules: [CHECKED_COPY, UNCHECKED_COPY, WAITING_COPY, OWN], approved: 1, proposed: 1, pending: false };

beforeEach(() => {
  vi.mocked(getProjectRules).mockReset().mockResolvedValue(WITH_COPIES);
  vi.mocked(includeProjectRule).mockReset().mockResolvedValue(WITH_COPIES);
  vi.mocked(excludeProjectRule).mockReset();
});

afterEach(() => {
  clearSession();
});

describe("practice rules in a bulk audit", () => {
  it("shows the practice's rules as checkboxes apart from this audit's own rules", async () => {
    render(<RulesEditor projectId="project-11" />);

    const practice = await screen.findByRole("list", { name: "Practice rules" });

    expect(within(practice).getByRole("checkbox", { name: ROS_QUESTION })).toBeChecked();
    expect(within(practice).getByText("Billed codes: 99310")).toBeInTheDocument();
    expect(within(practice).getByRole("checkbox", { name: "Signature is missing" })).not.toBeChecked();
    expect(within(practice).getByText("Signature absent")).toBeInTheDocument();
    expect(within(practice).getByText("4 notes")).toBeInTheDocument();
    expect(within(practice).getByText("Not checked on 3 notes")).toBeInTheDocument();
    expect(within(practice).queryByText(EXAM_QUESTION)).not.toBeInTheDocument();
    expect(within(practice).queryByRole("button")).not.toBeInTheDocument();
    const own = screen.getByRole("list", { name: "This audit's rules" });
    expect(within(own).getByText(PLAN_QUESTION)).toBeInTheDocument();
    expect(within(own).getByText("Billed codes: 99213")).toBeInTheDocument();
    expect(within(own).queryByText(ROS_QUESTION)).not.toBeInTheDocument();
    expect(screen.getByText("1 to approve")).toBeInTheDocument();
  });

  it("unchecks a practice rule for this audit only and checks another back", async () => {
    const excluded = { ...WITH_COPIES, rules: [{ ...CHECKED_COPY, status: "excluded" as const, hits: 0 }, UNCHECKED_COPY, WAITING_COPY, OWN], approved: 0 };
    vi.mocked(excludeProjectRule).mockResolvedValue(excluded);
    render(<RulesEditor projectId="project-12" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("checkbox", { name: ROS_QUESTION }));

    expect(excludeProjectRule).toHaveBeenCalledWith("project-12", "copy-1");
    await waitFor(() => expect(screen.getByRole("checkbox", { name: ROS_QUESTION })).not.toBeChecked());
    await waitFor(() => expect(screen.getByRole("checkbox", { name: "Signature is missing" })).toBeEnabled());
    await user.click(screen.getByRole("checkbox", { name: "Signature is missing" }));
    expect(includeProjectRule).toHaveBeenCalledWith("project-12", "copy-2");
  });

  it("offers Add practice rules to an admin when the practice has none and nothing to a coder", async () => {
    vi.mocked(getProjectRules).mockResolvedValue(NO_RULES);
    setSession({ access_token: "token", user: { ...CODER, role: "admin" } });
    const { unmount } = render(<RulesEditor projectId="project-13" />);

    const link = await screen.findByRole("link", { name: "Add practice rules" });

    expect(link).toHaveAttribute("href", "/settings/setup?section=rules");
    expect(screen.queryByRole("list", { name: "Practice rules" })).not.toBeInTheDocument();
    unmount();
    setSession({ access_token: "token", user: CODER });
    render(<RulesEditor projectId="project-14" />);
    expect(await screen.findByText("No rules yet")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Add practice rules" })).not.toBeInTheDocument();
  });

  it("says the rule results are updating while the practice's change is re-checked", async () => {
    vi.mocked(getProjectRules).mockResolvedValue({ ...WITH_COPIES, pending: true });
    render(<RulesEditor projectId="project-15" />);

    expect(await screen.findByText("Updating rule results")).toBeInTheDocument();
  });
});
