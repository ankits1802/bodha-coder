import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { currentToast, runToastAction } from "@/components/shared/toast/toastStore";
import { ApiError } from "@/lib/api/errors";
import { approveNotes, assignNotes, reopenNotes, voidNotes } from "@/lib/api/notes";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, NOVEMBER, ROW, page } from "./fixtures";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/queue",
  useRouter: () => router,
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
  remindNotes: vi.fn(),
  remindProvider: vi.fn(),
  reopenNotes: vi.fn(),
  retryFailedNotes: vi.fn(),
  retryNote: vi.fn(),
  voidNotes: vi.fn(),
}));

describe("queue assignment and bulk actions", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue(page([ROW]));
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getQueue).mockReset();
    router.replace.mockReset();
    search.value = "";
  });

  it("filters to my notes from the menu and with the M key", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });
    fireEvent.click(screen.getByRole("combobox", { name: "Assigned" }));
    fireEvent.click(screen.getByRole("option", { name: "Mine" }));
    expect(router.replace).toHaveBeenLastCalledWith("/queue?assigned=me", { scroll: false });
    router.replace.mockClear();
    fireEvent.keyDown(window, { key: "m" });
    expect(router.replace).toHaveBeenLastCalledWith("/queue?assigned=me", { scroll: false });
  });

  it("assigns the selected notes to the coder", async () => {
    vi.mocked(assignNotes).mockResolvedValue({ assigned: ["note-1"] });
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Select Marisol Reyes" }));
    fireEvent.click(screen.getByRole("button", { name: "Assign to…" }));
    fireEvent.click(screen.getByRole("combobox", { name: "Person" }));
    fireEvent.click(screen.getByRole("option", { name: "Priya Nair" }));
    fireEvent.click(screen.getByRole("button", { name: "Assign" }));
    await waitFor(() => expect(assignNotes).toHaveBeenCalledWith(["note-1"], "user-1"));
    expect(await screen.findByText("1 assigned")).toBeInTheDocument();
  });

  it("voids an unread note only once a reason is given", async () => {
    vi.mocked(getQueue).mockResolvedValue(page([{ ...ROW, status: "queued", lane: null, lane_reason: null }]));
    vi.mocked(voidNotes).mockResolvedValue({ voided: ["note-1"] });
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Select Marisol Reyes" }));
    fireEvent.click(screen.getByRole("button", { name: "Void 1" }));
    expect(screen.getByRole("heading", { name: "Void 1 note?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Void 1 note" }));
    expect(await screen.findByText("Give the reason")).toBeInTheDocument();
    expect(voidNotes).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole("textbox", { name: "Reason" }), { target: { value: "Uploaded to the wrong provider" } });
    fireEvent.click(screen.getByRole("button", { name: "Void 1 note" }));
    await waitFor(() => expect(voidNotes).toHaveBeenCalledWith(["note-1"], "Uploaded to the wrong provider"));
    expect(await screen.findByText("1 voided")).toBeInTheDocument();
  });

  it("does not offer a coder to void a note Bodha has read", async () => {
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Select Marisol Reyes" }));
    expect(screen.queryByRole("button", { name: "Void 1" })).not.toBeInTheDocument();
  });
});

describe("approving every matching note", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
  });

  afterEach(() => {
    clearSession();
    search.value = "";
  });

  it("approves the lane in one click and undoes it from the toast", async () => {
    search.value = "lane=approve";
    vi.mocked(getQueue).mockResolvedValue(page([{ ...ROW, lane: "approve", lane_reason: "matches" }]));
    vi.mocked(approveNotes).mockResolvedValue({ approved: ["note-1"] });
    vi.mocked(reopenNotes).mockResolvedValue({ reopened: ["note-1"] });
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve all 1" }));
    await waitFor(() => expect(approveNotes).toHaveBeenCalledWith(["note-1"]));
    await waitFor(() => expect(currentToast()?.message).toBe("1 approved"));
    expect(currentToast()?.action?.label).toBe("Undo");
    runToastAction();
    await waitFor(() => expect(reopenNotes).toHaveBeenCalledWith(["note-1"]));
    await waitFor(() => expect(currentToast()?.message).toBe("1 back in the queue"));
  });

  it("says why an undo did not work after the queue is left", async () => {
    search.value = "lane=approve";
    vi.mocked(getQueue).mockResolvedValue(page([{ ...ROW, lane: "approve", lane_reason: "matches" }]));
    vi.mocked(approveNotes).mockResolvedValue({ approved: ["note-1"] });
    vi.mocked(reopenNotes).mockRejectedValue(new ApiError(409, "conflict", "this note was exported"));
    const { unmount } = render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve all 1" }));
    await waitFor(() => expect(currentToast()?.message).toBe("1 approved"));
    unmount();
    runToastAction();
    await waitFor(() => expect(currentToast()?.message).toBe("This note was exported"));
  });

  it("says how many notes were left for review one by one", async () => {
    search.value = "lane=approve";
    vi.mocked(getQueue).mockResolvedValue(page([{ ...ROW, lane: "approve", lane_reason: "matches" }]));
    vi.mocked(approveNotes).mockResolvedValue({ approved: [] });
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve all 1" }));
    await waitFor(() => expect(currentToast()?.message).toBe("0 approved · 1 left for review one by one"));
  });
});