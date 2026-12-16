import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { approveProjectRule, draftProjectRules, getProjectRules } from "@/lib/api/audits";
import { RulesEditor } from "../RulesEditor";
import { APPROVED, COMBINED, HIGH, NO_RULES, PROPOSED, REQUEST, SIGNATURE, rowOf } from "./ruleFixtures";

vi.mock("@/lib/api/audits", () => ({
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
  includeProjectRule: vi.fn(),
  excludeProjectRule: vi.fn(),
}));

beforeEach(() => {
  vi.mocked(getProjectRules).mockReset().mockResolvedValue(NO_RULES);
  vi.mocked(draftProjectRules).mockReset();
  vi.mocked(approveProjectRule).mockReset();
});

describe("RulesEditor", () => {
  it("turns the coder's words into proposed rules and names the part it could not check", async () => {
    vi.mocked(draftProjectRules).mockResolvedValue({ rules: [HIGH], unmapped: [{ text: "Note how long each call lasted.", reason: "outside_records" }] });
    render(<RulesEditor projectId="project-1" />);
    expect(await screen.findByText("No rules yet")).toBeInTheDocument();
    vi.mocked(getProjectRules).mockResolvedValue(PROPOSED);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("What should Bodha look for?"), REQUEST);
    await user.click(screen.getByRole("button", { name: "Turn into rules" }));

    expect(draftProjectRules).toHaveBeenCalledWith("project-1", REQUEST);
    const list = await screen.findByRole("list", { name: "This audit's rules" });
    expect(within(list).getByText("Billed 99310")).toBeInTheDocument();
    expect(within(list).getByText("Billed codes: 99310")).toBeInTheDocument();
    expect(within(list).getByText("Note how long each call lasted. · It needs records outside the note")).toBeInTheDocument();
    expect(screen.getByText("1 to approve")).toBeInTheDocument();
    expect(screen.getByLabelText("What should Bodha look for?")).toHaveValue("");
  });

  it("approves a rule and then shows how many notes it flags", async () => {
    vi.mocked(getProjectRules).mockResolvedValue(PROPOSED);
    vi.mocked(approveProjectRule).mockResolvedValue(APPROVED);
    render(<RulesEditor projectId="project-2" />);

    await userEvent.setup().click(await screen.findByRole("button", { name: "Approve" }));

    expect(approveProjectRule).toHaveBeenCalledWith("project-2", "rule-1");
    expect(await screen.findByText("12 notes")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
  });

  it("disables every other action while one is pending, so a press is never silently dropped", async () => {
    vi.mocked(getProjectRules).mockResolvedValue({ pending: false, rules: [HIGH, { ...SIGNATURE, kind: "custom", params: { question: "Is the review of systems missing or not documented system by system?", codes: [] } }], approved: 0, proposed: 2 });
    vi.mocked(approveProjectRule).mockReturnValue(new Promise(() => undefined));
    render(<RulesEditor projectId="project-5" />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("What should Bodha look for?"), "Flag 99310 visits.");

    await user.click(within(rowOf("Billed 99310")).getByRole("button", { name: "Approve" }));

    const other = rowOf("Is the review of systems missing or not documented system by system?");
    expect(within(other).getByRole("button", { name: "Approve" })).toBeDisabled();
    expect(within(other).getByRole("button", { name: "Remove" })).toBeDisabled();
    expect(within(rowOf("Billed 99310")).getByRole("button", { name: "Edit" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Turn into rules" })).toBeDisabled();
  });

  it("names a part of a combined rule instead of asking to approve or remove it on its own", async () => {
    const parts = { part_of: ["rule-3"] };
    vi.mocked(getProjectRules).mockResolvedValue({ pending: false, rules: [{ ...HIGH, ...parts }, { ...SIGNATURE, ...parts }, COMBINED], approved: 0, proposed: 1 });
    render(<RulesEditor projectId="project-6" />);

    await screen.findByText("All of 2 rules");
    const part = rowOf("Billed 99310");

    expect(within(part).getByText("Part of a combined rule")).toBeInTheDocument();
    expect(within(part).queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(within(part).queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
    expect(within(rowOf("All of 2 rules")).getByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByText("1 to approve")).toBeInTheDocument();
  });

  it("says how many notes an approved rule could not check instead of counting them as clear", async () => {
    vi.mocked(getProjectRules).mockResolvedValue({ pending: false, rules: [{ ...SIGNATURE, status: "approved", hits: 2, unchecked: 3 }], approved: 1, proposed: 0 });
    render(<RulesEditor projectId="project-7" />);

    expect(await screen.findByText("2 notes")).toBeInTheDocument();
    expect(screen.getByText("Not checked on 3 notes")).toBeInTheDocument();
  });

});
