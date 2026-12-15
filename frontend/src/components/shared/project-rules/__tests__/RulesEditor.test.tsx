import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { approveProjectRule, draftProjectRules, getProjectRules } from "@/lib/api/audits";
import type { ProjectRule, ProjectRules } from "@/lib/api/types";
import { RulesEditor, RulesPanel } from "../RulesEditor";
import { useProjectRules } from "../useProjectRules";
import type { SpeechRecognizer } from "../useDictation";

vi.mock("@/lib/api/audits", () => ({
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
}));

const REQUEST = "Look for phone calls billed as visits. Note how long each call lasted.";
const CHECKED = { unchecked: 0, part_of: [] };
const HIGH: ProjectRule = { id: "rule-1", kind: "billed_code_in", params: { codes: ["99310"] }, source: "Look for phone calls billed as visits.", status: "proposed", hits: 0, ...CHECKED };
const PROPOSED: ProjectRules = { rules: [HIGH], approved: 0, proposed: 1 };
const APPROVED: ProjectRules = { rules: [{ ...HIGH, status: "approved", hits: 12 }], approved: 1, proposed: 0 };
const SIGNATURE: ProjectRule = { ...HIGH, id: "rule-2", kind: "required_element_absent", params: { element: "signature" } };
const COMBINED: ProjectRule = { ...HIGH, id: "rule-3", kind: "all_of", params: { rule_ids: ["rule-1", "rule-2"] } };

let recognizers: SpeechRecognizer[] = [];

class FakeRecognizer {
  continuous = false;
  interimResults = false;
  lang = "";
  onresult = null;
  onend = null;
  onerror = null;
  constructor() {
    recognizers.push(this as unknown as SpeechRecognizer);
  }
  start() {}
  stop() {}
}

function rowOf(title: string): HTMLElement {
  const row = screen.getAllByText(title)[0]?.closest("li");
  if (!row) throw new Error(`no row for ${title}`);
  return row;
}

beforeEach(() => {
  recognizers = [];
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
    vi.mocked(getProjectRules).mockResolvedValue({ rules: [HIGH, { ...SIGNATURE, kind: "ros_minimal", params: {} }], approved: 0, proposed: 2 });
    vi.mocked(approveProjectRule).mockReturnValue(new Promise(() => undefined));
    render(<RulesEditor projectId="project-5" />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("What should Bodha look for?"), "Flag 99310 visits.");

    await user.click(within(rowOf("Billed 99310")).getByRole("button", { name: "Approve" }));

    const other = rowOf("Review of systems is one line or missing");
    expect(within(other).getByRole("button", { name: "Approve" })).toBeDisabled();
    expect(within(other).getByRole("button", { name: "Remove" })).toBeDisabled();
    expect(within(rowOf("Billed 99310")).getByRole("button", { name: "Edit" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Turn into rules" })).toBeDisabled();
  });

  it("names a part of a combined rule instead of asking to approve or remove it on its own", async () => {
    const parts = { part_of: ["rule-3"] };
    vi.mocked(getProjectRules).mockResolvedValue({ rules: [{ ...HIGH, ...parts }, { ...SIGNATURE, ...parts }, COMBINED], approved: 0, proposed: 1 });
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
    vi.mocked(getProjectRules).mockResolvedValue({ rules: [{ ...SIGNATURE, status: "approved", hits: 2, unchecked: 3 }], approved: 1, proposed: 0 });
    render(<RulesEditor projectId="project-7" />);

    expect(await screen.findByText("2 notes")).toBeInTheDocument();
    expect(screen.getByText("Not checked on 3 notes")).toBeInTheDocument();
  });

  it("offers Dictate only where the browser can take speech", async () => {
    const { unmount } = render(<RulesEditor projectId="project-3" />);
    await screen.findByText("No rules yet");
    expect(screen.queryByRole("button", { name: "Dictate" })).not.toBeInTheDocument();
    unmount();

    (window as unknown as Record<string, unknown>).webkitSpeechRecognition = FakeRecognizer;
    render(<RulesEditor projectId="project-4" />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Dictate" })).toBeInTheDocument());
  });

  it("says why dictation stopped when the browser refuses the microphone", async () => {
    (window as unknown as Record<string, unknown>).webkitSpeechRecognition = FakeRecognizer;
    render(<RulesEditor projectId="project-8" />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Dictate" }));

    act(() => recognizers[0]?.onerror?.({ error: "not-allowed" }));

    expect(screen.getByText("Bodha can't use the microphone. Allow it for this site and try again.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Dictate" })).toHaveAttribute("aria-pressed", "false");
  });

  it("keeps every dictated word past the limit and asks to shorten it instead of cutting the end", async () => {
    (window as unknown as Record<string, unknown>).webkitSpeechRecognition = FakeRecognizer;
    render(<RulesEditor projectId="project-9" />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Dictate" }));
    const spoken = "a".repeat(2001);

    act(() => recognizers[0]?.onresult?.({ resultIndex: 0, results: [{ isFinal: true, 0: { transcript: spoken } }] }));

    expect(screen.getByLabelText("What should Bodha look for?")).toHaveValue(spoken);
    expect(screen.getByText("At most 2,000 characters; shorten it to turn it into rules")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Turn into rules" })).toBeDisabled();
  });
});

function ClosablePanel() {
  const state = useProjectRules("project-10");
  const [open, setOpen] = useState(true);
  return (
    <>
      <button type="button" onClick={() => setOpen(!open)}>
        Toggle
      </button>
      {open ? <RulesPanel state={state} /> : null}
    </>
  );
}

describe("RulesPanel", () => {
  it("keeps the request and what Bodha could not map while the drawer holding it is closed", async () => {
    vi.mocked(draftProjectRules).mockResolvedValue({ rules: [], unmapped: [{ text: "Note how long each call lasted.", reason: "not_recorded" }] });
    render(<ClosablePanel />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("What should Bodha look for?"), "Note how long each call lasted.");
    await user.click(screen.getByRole("button", { name: "Turn into rules" }));
    await screen.findByText("Note how long each call lasted. · A note doesn't record it in a way Bodha can check");
    fireEvent.change(screen.getByLabelText("What should Bodha look for?"), { target: { value: "Flag 99310 visits." } });

    await user.click(screen.getByRole("button", { name: "Toggle" }));
    await user.click(screen.getByRole("button", { name: "Toggle" }));

    expect(screen.getByLabelText("What should Bodha look for?")).toHaveValue("Flag 99310 visits.");
    expect(screen.getByText("Note how long each call lasted. · A note doesn't record it in a way Bodha can check")).toBeInTheDocument();
  });
});
