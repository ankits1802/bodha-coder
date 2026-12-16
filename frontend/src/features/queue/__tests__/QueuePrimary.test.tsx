import { fireEvent, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { forgetRemote } from "@/hooks/remoteCache";
import { getGroupRound } from "@/lib/api/rounds";
import type { GroupRound } from "@/lib/api/types";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueHeaderActions } from "../components/QueueHeaderActions";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, NOVEMBER, ROW, page } from "./fixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("lane=approve&group=level_correct"),
  usePathname: () => "/queue",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/api/work", () => ({
  getQueue: vi.fn(),
  getQueueBatches: vi.fn(),
  getQueueFolders: vi.fn(),
  getQueueViews: vi.fn(),
  saveQueueView: vi.fn(),
  deleteQueueView: vi.fn(),
}));
vi.mock("@/lib/api/uploads", () => ({ getProviders: vi.fn(), renameBatch: vi.fn(), voidBatch: vi.fn() }));
vi.mock("@/lib/api/rounds", () => ({ getGroupRound: vi.fn(), drawRound: vi.fn(), checkSample: vi.fn(), approveRound: vi.fn() }));
vi.mock("@/lib/api/notes", () => ({
  approveNotes: vi.fn(),
  assignNotes: vi.fn(),
  voidNotes: vi.fn(),
  remindNotes: vi.fn(),
  remindProvider: vi.fn(),
  reopenNotes: vi.fn(),
  retryFailedNotes: vi.fn(),
  retryNote: vi.fn(),
}));

const MATCHING = { ...ROW, lane: "approve" as const, lane_reason: "matches" as const, level_group: "level_correct" as const };
const PASSED: GroupRound = {
  level_group: "level_correct",
  project_id: null,
  percent: 5,
  waiting: 0,
  ended: false,
  round: { id: "round-1", notes: 40, next_page: 40, samples: [], status: "approvable", widened: false },
};

function header(selecting: boolean) {
  return <QueueHeaderActions project={null} failed={0} retrying={false} onRetry={vi.fn()} nextHref={null} approvable={3} approving={false} onApprove={vi.fn()} primary={!selecting} />;
}

describe("the queue's one primary", () => {
  it("is Approve all while no row is ticked", () => {
    render(header(false));
    expect(screen.getByRole("button", { name: "Approve all 3" })).toHaveClass("bg-primary");
  });

  it("steps Approve all down to secondary while rows are ticked, leaving the selection bar's Approve N the one primary", () => {
    render(header(true));
    expect(screen.getByRole("button", { name: "Approve all 3" })).not.toHaveClass("bg-primary");
  });
});

describe("the queue's one primary beside a passed sample", () => {
  afterEach(() => {
    clearSession();
    forgetRemote("round:level_correct:");
    vi.resetAllMocks();
  });

  it("is the sample's Approve N notes, with Approve all a step down, until rows are ticked", async () => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue(page([MATCHING]));
    vi.mocked(getGroupRound).mockResolvedValue(PASSED);
    render(<QueueScreen />);

    const sample = await screen.findByRole("button", { name: "Approve 40 notes" });
    const all = await screen.findByRole("button", { name: "Approve all 1" });
    expect(sample).toHaveClass("bg-primary");
    expect(all).not.toHaveClass("bg-primary");

    fireEvent.click(screen.getByRole("checkbox", { name: "Select Marisol Reyes" }));

    expect(screen.getByRole("button", { name: "Approve 1" })).toHaveClass("bg-primary");
    expect(screen.getByRole("button", { name: "Approve 40 notes" })).not.toHaveClass("bg-primary");
    expect(screen.getByRole("button", { name: "Approve all 1" })).not.toHaveClass("bg-primary");
  });
});
