import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { QUESTION, REQUEST, ROS_QUESTION } from "@/components/shared/project-rules/__tests__/ruleFixtures";
import { PRACTICE_RULES_KEY } from "@/components/shared/project-rules/useProjectRules";
import { forgetRemote } from "@/hooks/remoteCache";
import { approvePracticeRule, draftPracticeRules, getPracticeRules } from "@/lib/api/practice";
import type { ProjectRule, ProjectRules } from "@/lib/api/types";
import { PracticeRulesSection } from "../PracticeRulesSection";
import { NAV_ORDER, isNavKey } from "../setupModel";
import { SETUP_TEXT } from "../strings";

vi.mock("@/lib/api/practice", () => ({
  getPracticeRules: vi.fn(),
  draftPracticeRules: vi.fn(),
  approvePracticeRule: vi.fn(),
  editPracticeRule: vi.fn(),
  removePracticeRule: vi.fn(),
}));

const RULE: ProjectRule = { ...QUESTION, id: "practice-1" };
const PROPOSED: ProjectRules = { rules: [RULE], approved: 0, proposed: 1, pending: false };
const EMPTY: ProjectRules = { rules: [], approved: 0, proposed: 0, pending: false };

beforeEach(() => {
  forgetRemote(PRACTICE_RULES_KEY);
  vi.mocked(getPracticeRules).mockReset();
  vi.mocked(draftPracticeRules).mockReset();
  vi.mocked(approvePracticeRule).mockReset();
});

describe("the practice's rules in Setup", () => {
  it("lists Rules among the setup sections", () => {
    expect(NAV_ORDER).toContain("rules");
    expect(isNavKey("rules")).toBe(true);
    expect(SETUP_TEXT.sections.rules).toBe("Rules");
  });

  it("turns an admin's words into proposed practice rules", async () => {
    vi.mocked(getPracticeRules).mockResolvedValueOnce(EMPTY).mockResolvedValue(PROPOSED);
    vi.mocked(draftPracticeRules).mockResolvedValue({ rules: [RULE], unmapped: [] });
    render(<PracticeRulesSection />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("What should Bodha look for?"), REQUEST);
    await user.click(screen.getByRole("button", { name: "Turn into rules" }));

    expect(draftPracticeRules).toHaveBeenCalledWith(REQUEST);
    const list = await screen.findByRole("list", { name: "Practice rules" });
    expect(within(list).getByText(ROS_QUESTION)).toBeInTheDocument();
    expect(within(list).getByText("Billed codes: 99310")).toBeInTheDocument();
    expect(screen.getByText("1 to approve")).toBeInTheDocument();
  });

  it("approves a practice rule without counting notes or offering a checkbox", async () => {
    vi.mocked(getPracticeRules).mockResolvedValue(PROPOSED);
    vi.mocked(approvePracticeRule).mockResolvedValue({ rules: [{ ...RULE, status: "approved" }], approved: 1, proposed: 0, pending: true });
    render(<PracticeRulesSection />);

    await userEvent.setup().click(await screen.findByRole("button", { name: "Approve" }));

    expect(approvePracticeRule).toHaveBeenCalledWith("practice-1");
    expect(await screen.findByText("Approved")).toBeInTheDocument();
    expect(screen.getByText("Updating rule results")).toBeInTheDocument();
    expect(screen.queryByText("0 notes")).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });
});
