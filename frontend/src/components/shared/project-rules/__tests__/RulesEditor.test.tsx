import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { approveProjectRule, draftProjectRules, getProjectRules } from "@/lib/api/audits";
import type { ProjectRule, ProjectRules } from "@/lib/api/types";
import { RulesEditor } from "../RulesEditor";

vi.mock("@/lib/api/audits", () => ({
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
}));

const REQUEST = "Look for phone calls billed as visits. Note how long each call lasted.";
const HIGH: ProjectRule = { id: "rule-1", kind: "billed_code_in", params: { codes: ["99310"] }, source: "Look for phone calls billed as visits.", status: "proposed", hits: 0 };
const PROPOSED: ProjectRules = { rules: [HIGH], approved: 0, proposed: 1 };
const APPROVED: ProjectRules = { rules: [{ ...HIGH, status: "approved", hits: 12 }], approved: 1, proposed: 0 };

beforeEach(() => {
  vi.mocked(getProjectRules).mockReset().mockResolvedValue({ rules: [], approved: 0, proposed: 0 });
  vi.mocked(draftProjectRules).mockReset();
  vi.mocked(approveProjectRule).mockReset();
});

afterEach(() => {
  delete (window as unknown as Record<string, unknown>).webkitSpeechRecognition;
});

describe("RulesEditor", () => {
  it("turns the coder's words into proposed rules and names the part it could not check", async () => {
    vi.mocked(draftProjectRules).mockResolvedValue({ rules: [HIGH], unmapped: [{ text: "Note how long each call lasted.", reason: "not_recorded" }] });
    render(<RulesEditor projectId="project-1" />);
    expect(await screen.findByText("No rules yet")).toBeInTheDocument();
    vi.mocked(getProjectRules).mockResolvedValue(PROPOSED);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("What should Bodha look for?"), REQUEST);
    await user.click(screen.getByRole("button", { name: "Turn into rules" }));

    expect(draftProjectRules).toHaveBeenCalledWith("project-1", REQUEST);
    const list = await screen.findByRole("list", { name: "Rules for this project" });
    expect(within(list).getByText("Billed 99310")).toBeInTheDocument();
    expect(within(list).getByText("Billed codes: 99310")).toBeInTheDocument();
    expect(within(list).getByText("Note how long each call lasted. · A note doesn't record it in a way Bodha can check")).toBeInTheDocument();
    expect(screen.getByText("1 to approve")).toBeInTheDocument();
  });

  it("approves a rule and then shows how many notes it flags", async () => {
    vi.mocked(getProjectRules).mockResolvedValue(PROPOSED);
    vi.mocked(approveProjectRule).mockResolvedValue(APPROVED);
    const onChange = vi.fn();
    render(<RulesEditor projectId="project-2" onChange={onChange} />);

    await userEvent.setup().click(await screen.findByRole("button", { name: "Approve" }));

    expect(approveProjectRule).toHaveBeenCalledWith("project-2", "rule-1");
    expect(await screen.findByText("12 notes")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
    expect(onChange).toHaveBeenCalledWith(APPROVED);
  });

  it("offers Dictate only where the browser can take speech", async () => {
    const { unmount } = render(<RulesEditor projectId="project-3" />);
    await screen.findByText("No rules yet");
    expect(screen.queryByRole("button", { name: "Dictate" })).not.toBeInTheDocument();
    unmount();

    (window as unknown as Record<string, unknown>).webkitSpeechRecognition = class {};
    render(<RulesEditor projectId="project-4" />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Dictate" })).toBeInTheDocument());
  });
});
