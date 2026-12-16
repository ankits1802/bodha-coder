import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getProjectRules } from "@/lib/api/audits";
import { RulesEditor } from "../RulesEditor";
import { NO_RULES, allowSpeech, forgetSpeech, recognizers } from "./ruleFixtures";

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
});

afterEach(forgetSpeech);

describe("dictating a rule request", () => {
  it("offers Dictate only where the browser can take speech", async () => {
    const { unmount } = render(<RulesEditor projectId="project-3" />);
    await screen.findByText("No rules yet");
    expect(screen.queryByRole("button", { name: "Dictate" })).not.toBeInTheDocument();
    unmount();

    allowSpeech();
    render(<RulesEditor projectId="project-4" />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Dictate" })).toBeInTheDocument());
  });

  it("says why dictation stopped when the browser refuses the microphone", async () => {
    allowSpeech();
    render(<RulesEditor projectId="project-8" />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Dictate" }));

    act(() => recognizers[0]?.onerror?.({ error: "not-allowed" }));

    expect(screen.getByText("Bodha can't use the microphone. Allow it for this site and try again.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Dictate" })).toHaveAttribute("aria-pressed", "false");
  });

  it("keeps every dictated word past the limit and asks to shorten it instead of cutting the end", async () => {
    allowSpeech();
    render(<RulesEditor projectId="project-9" />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Dictate" }));
    const spoken = "a".repeat(2001);

    act(() => recognizers[0]?.onresult?.({ resultIndex: 0, results: [{ isFinal: true, 0: { transcript: spoken } }] }));

    expect(screen.getByLabelText("What should Bodha look for?")).toHaveValue(spoken);
    expect(screen.getByText("At most 2,000 characters; shorten it to turn it into rules")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Turn into rules" })).toBeDisabled();
  });
});
