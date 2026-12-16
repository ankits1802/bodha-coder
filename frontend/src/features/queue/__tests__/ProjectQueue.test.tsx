import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { retryFailedNotes } from "@/lib/api/notes";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, NOVEMBER, ROW, page } from "./fixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("project=project-1&lane=approve"),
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

const PROJECT = { id: "project-1", name: "Two-year chart review" };
const MATCHING = { ...ROW, lane: "approve" as const, lane_reason: "matches" as const, level_group: "level_correct" as const };

describe("the review queue of one audit project", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue({ ...page([MATCHING], 3), project: PROJECT });
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getQueue).mockReset();
  });

  it("asks for the project's notes and keeps the project in every note link", async () => {
    render(<QueueScreen />);
    const link = await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ project_id: "project-1", lane: "approve" }), "");
    expect(link).toHaveAttribute("href", "/notes/note-1?lane=approve&project=project-1&folders=month&folder=2026-11");
    expect(screen.getByRole("link", { name: "Review next" })).toHaveAttribute("href", "/notes/note-1?lane=approve&project=project-1&folders=month&folder=2026-11");
    expect(screen.getByRole("link", { name: "Two-year chart review" })).toHaveAttribute("href", "/audit/project-1");
  });

  it("confirms audit levels instead of approving and reads failures of the project only", async () => {
    vi.mocked(retryFailedNotes).mockResolvedValue({ queued: [] });
    render(<QueueScreen />);
    const header = (await screen.findByRole("button", { name: "Confirm 1 audit level" })).parentElement as HTMLElement;
    expect(within(header).queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save view" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Read 3 again" }));
    expect(retryFailedNotes).toHaveBeenCalledWith(null, "project-1");
  });
});
