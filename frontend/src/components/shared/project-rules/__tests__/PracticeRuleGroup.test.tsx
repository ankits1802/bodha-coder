import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { excludeProjectRule, getProjectRules, includeProjectRule } from "@/lib/api/audits";
import type { ProjectRule, ProjectRules } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { RulesEditor } from "../RulesEditor";
import { HIGH, NO_RULES, SIGNATURE } from "./ruleFixtures";

vi.mock("@/lib/api/audits", () => ({
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
  includeProjectRule: vi.fn(),
  excludeProjectRule: vi.fn(),
}));

const CHECKED_COPY: ProjectRule = { ...HIGH, id: "copy-1", practice_rule_id: "practice-1", status: "approved", hits: 4, unchecked: 3 };
const UNCHECKED_COPY: ProjectRule = { ...SIGNATURE, id: "copy-2", practice_rule_id: "practice-2", status: "excluded" };
const WAITING_COPY: ProjectRule = { ...HIGH, id: "copy-3", practice_rule_id: "practice-3", params: { codes: ["99309"] } };
const OWN: ProjectRule = { ...HIGH, id: "own-1", params: { codes: ["99213"] } };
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

    expect(within(practice).getByRole("checkbox", { name: "Billed 99310" })).toBeChecked();
    expect(within(practice).getByRole("checkbox", { name: "Signature is missing" })).not.toBeChecked();
    expect(within(practice).getByText("4 notes")).toBeInTheDocument();
    expect(within(practice).getByText("Not checked on 3 notes")).toBeInTheDocument();
    expect(within(practice).queryByText("Billed 99309")).not.toBeInTheDocument();
    expect(within(practice).queryByRole("button")).not.toBeInTheDocument();
    const own = screen.getByRole("list", { name: "This audit's rules" });
    expect(within(own).getByText("Billed 99213")).toBeInTheDocument();
    expect(within(own).queryByText("Billed 99310")).not.toBeInTheDocument();
    expect(screen.getByText("1 to approve")).toBeInTheDocument();
  });

  it("unchecks a practice rule for this audit only and checks another back", async () => {
    const excluded = { ...WITH_COPIES, rules: [{ ...CHECKED_COPY, status: "excluded" as const, hits: 0 }, UNCHECKED_COPY, WAITING_COPY, OWN], approved: 0 };
    vi.mocked(excludeProjectRule).mockResolvedValue(excluded);
    render(<RulesEditor projectId="project-12" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("checkbox", { name: "Billed 99310" }));

    expect(excludeProjectRule).toHaveBeenCalledWith("project-12", "copy-1");
    await waitFor(() => expect(screen.getByRole("checkbox", { name: "Billed 99310" })).not.toBeChecked());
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
