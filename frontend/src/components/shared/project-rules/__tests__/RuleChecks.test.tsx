import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { writeRemote } from "@/hooks/remoteCache";
import { READING_POLL_MS } from "@/hooks/useWhileReading";
import { ApiError } from "@/lib/api/errors";
import { estimateRuleChecks, getRuleChecks, startRuleChecks } from "@/lib/api/ruleChecks";
import { RuleChecks } from "../RuleChecks";
import { rulesKey } from "../useProjectRules";

vi.mock("@/lib/api/ruleChecks", () => ({
  getRuleChecks: vi.fn(),
  estimateRuleChecks: vi.fn(),
  startRuleChecks: vi.fn(),
}));

const IDLE = { done: 0, total: 0 };
const NOTHING = { notes: 0, cents: 0 };

beforeEach(() => {
  vi.mocked(getRuleChecks).mockReset().mockResolvedValue(IDLE);
  vi.mocked(estimateRuleChecks).mockReset().mockResolvedValue({ notes: 1240, cents: 1240 });
  vi.mocked(startRuleChecks).mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("RuleChecks", () => {
  it("names how many read notes it will check and about what it costs, and starts only on a press", async () => {
    vi.mocked(startRuleChecks).mockResolvedValue({ done: 0, total: 1240 });
    render(<RuleChecks projectId="project-1" />);
    const button = await screen.findByRole("button", { name: "Check 1,240 read notes · about $12.40" });
    expect(startRuleChecks).not.toHaveBeenCalled();
    vi.mocked(estimateRuleChecks).mockResolvedValue(NOTHING);

    await userEvent.setup().click(button);

    expect(startRuleChecks).toHaveBeenCalledWith("project-1");
    expect(await screen.findByRole("status")).toHaveTextContent("Checking 0 of 1,240");
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
  });

  it("shows how far the check has got and offers what is left once it ends", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(getRuleChecks).mockResolvedValue({ done: 312, total: 1240 });
    vi.mocked(estimateRuleChecks).mockResolvedValue(NOTHING);
    render(<RuleChecks projectId="project-2" />);
    expect(await screen.findByRole("status")).toHaveTextContent("Checking 312 of 1,240");
    expect(screen.queryByRole("button")).toBeNull();
    vi.mocked(getRuleChecks).mockResolvedValue(IDLE);
    vi.mocked(estimateRuleChecks).mockResolvedValue({ notes: 3, cents: null });

    await vi.advanceTimersByTimeAsync(READING_POLL_MS);

    expect(await screen.findByRole("button", { name: "Check 3 read notes" })).toBeInTheDocument();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("asks for a new estimate when the project's rules change", async () => {
    vi.mocked(estimateRuleChecks).mockResolvedValue(NOTHING);
    render(<RuleChecks projectId="project-3" />);
    await waitFor(() => expect(estimateRuleChecks).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole("button")).toBeNull();
    vi.mocked(estimateRuleChecks).mockResolvedValue({ notes: 1, cents: 5 });

    act(() => writeRemote(rulesKey("project-3"), { rules: [], approved: 1, proposed: 0 }));

    expect(await screen.findByRole("button", { name: "Check 1 read note · about $0.05" })).toBeInTheDocument();
  });

  it("says why a start failed and keeps the button", async () => {
    vi.mocked(startRuleChecks).mockRejectedValue(new ApiError(409, "conflict", "The audit is closed"));
    render(<RuleChecks projectId="project-4" />);

    await userEvent.setup().click(await screen.findByRole("button", { name: "Check 1,240 read notes · about $12.40" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("The audit is closed");
    expect(screen.getByRole("button", { name: "Check 1,240 read notes · about $12.40" })).toBeInTheDocument();
  });
});
