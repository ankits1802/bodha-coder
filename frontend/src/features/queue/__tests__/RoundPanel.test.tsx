import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { forgetRemote } from "@/hooks/remoteCache";
import { approveRound, checkSample, drawRound, getGroupRound } from "@/lib/api/rounds";
import type { GroupRound, RoundSample } from "@/lib/api/types";
import { RoundPanel } from "../components/RoundPanel";
import { useGroupRound } from "../useGroupRound";

vi.mock("@/lib/api/rounds", () => ({ getGroupRound: vi.fn(), drawRound: vi.fn(), checkSample: vi.fn(), approveRound: vi.fn() }));

function sample(noteId: string, result: RoundSample["result"] = null): RoundSample {
  return { note_id: noteId, patient_name: `Patient ${noteId}`, provider_name: "Dr Rao", service_date: "2026-11-25", result, assigned_to: null };
}

function roundView(status: "checking" | "approvable", samples: RoundSample[], notes = 40): GroupRound {
  const round = { id: "round-1", notes, next_page: Math.min(notes, 200), samples, status, widened: false };
  return { level_group: "level_correct", project_id: null, percent: 5, waiting: 0, ended: false, round };
}

interface RoundProps {
  projectId: string;
  canAct: boolean;
  onApproved: () => void;
}

function Round({ projectId, canAct, onApproved }: RoundProps) {
  const round = useGroupRound("level_correct", projectId);
  return <RoundPanel group="level_correct" projectId={projectId} round={round} canAct={canAct} primary onApproved={onApproved} />;
}

const IDLE: GroupRound = { level_group: "level_correct", project_id: null, percent: 5, waiting: 1, ended: false, round: null };

describe("round panel", () => {
  afterEach(() => {
    forgetRemote("round:level_correct:");
    vi.mocked(getGroupRound).mockReset();
    vi.mocked(drawRound).mockReset();
    vi.mocked(checkSample).mockReset();
    vi.mocked(approveRound).mockReset();
  });

  it("draws a sample and lists the notes to check, with one note counted as one", async () => {
    vi.mocked(getGroupRound).mockResolvedValue(IDLE);
    vi.mocked(drawRound).mockResolvedValue(roundView("checking", [sample("n1")]));
    render(<Round projectId="" canAct onApproved={vi.fn()} />);
    const panel = await screen.findByRole("region", { name: "Level correct sample" });
    expect(within(panel).getByText("1 note waiting · 5% are sampled")).toBeInTheDocument();
    await userEvent.click(within(panel).getByRole("button", { name: "Draw a sample" }));
    expect(await within(panel).findByRole("button", { name: "Bodha is right for Patient n1" })).toBeInTheDocument();
    expect(within(panel).getByText("0 of 1 sampled notes checked, of 40 notes in the round")).toBeInTheDocument();
  });

  it("records a check and shows its result in place of the buttons", async () => {
    vi.mocked(getGroupRound).mockResolvedValue(roundView("checking", [sample("n1")]));
    vi.mocked(checkSample).mockResolvedValue(roundView("checking", [sample("n1", "changed")]));
    render(<Round projectId="" canAct onApproved={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Not right for Patient n1" }));
    expect(checkSample).toHaveBeenCalledWith("round-1", "n1", "changed");
    expect(await screen.findByText("Checked: not right")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bodha is right for Patient n1" })).not.toBeInTheDocument();
  });

  it("approves a passed round and says what was approved and what was left", async () => {
    const onApproved = vi.fn();
    vi.mocked(getGroupRound).mockResolvedValue(roundView("approvable", [sample("n1", "agreed")]));
    vi.mocked(approveRound).mockResolvedValue({ approved: ["n1", "n2"], skipped: ["n3"], more: true });
    render(<Round projectId="" canAct onApproved={onApproved} />);
    await userEvent.click(await screen.findByRole("button", { name: "Approve 40 notes" }));
    expect(await screen.findByText("2 notes approved · 1 left for review one by one · more to approve")).toBeInTheDocument();
    expect(onApproved).toHaveBeenCalledTimes(1);
  });

  it("draws and confirms a project's own round, linking each sample within the project", async () => {
    vi.mocked(getGroupRound).mockResolvedValue(roundView("approvable", [sample("n1", "agreed")]));
    vi.mocked(approveRound).mockResolvedValue({ approved: ["n1"], skipped: [], more: false });
    render(<Round projectId="project-1" canAct onApproved={vi.fn()} />);
    const panel = await screen.findByRole("region", { name: "Level correct sample" });
    expect(getGroupRound).toHaveBeenCalledWith("level_correct", "project-1");
    expect(within(panel).getByRole("link", { name: "Patient n1" })).toHaveAttribute("href", "/notes/n1?project=project-1");
    await userEvent.click(within(panel).getByRole("button", { name: "Confirm 40 notes" }));
    expect(await screen.findByText("1 audit level confirmed")).toBeInTheDocument();
    forgetRemote("round:level_correct:project-1");
  });

  it("says how many of a large round one click approves", async () => {
    vi.mocked(getGroupRound).mockResolvedValue(roundView("approvable", [sample("n1", "agreed")], 450));
    render(<Round projectId="" canAct onApproved={vi.fn()} />);
    expect(await screen.findByRole("button", { name: "Approve next 200 of 450" })).toBeInTheDocument();
  });

  it("says when the last sample missed and its notes went back for review one by one", async () => {
    vi.mocked(getGroupRound).mockResolvedValue({ ...IDLE, ended: true });
    render(<Round projectId="" canAct onApproved={vi.fn()} />);
    expect(await screen.findByText("The sample missed; these notes go back for one-by-one review")).toBeInTheDocument();
  });

  it("shows the sample without buttons to someone who cannot act", async () => {
    vi.mocked(getGroupRound).mockResolvedValue(roundView("approvable", [sample("n1")]));
    render(<Round projectId="" canAct={false} onApproved={vi.fn()} />);
    expect(await screen.findByText("Not checked")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("says when sampling is off", async () => {
    vi.mocked(getGroupRound).mockResolvedValue({ ...IDLE, percent: 0 });
    render(<Round projectId="" canAct onApproved={vi.fn()} />);
    expect(await screen.findByText("Sampling is off for this level")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Draw a sample" })).not.toBeInTheDocument();
  });
});
