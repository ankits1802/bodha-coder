import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { remindNotes } from "@/lib/api/notes";
import type { QueueRow } from "@/lib/api/types";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { QUEUE_TEXT } from "../strings";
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

const WAITING_VIEW = "lane=provider&reason=waiting_on_provider";
const MARISOL: QueueRow = { ...ROW, lane: "provider", lane_reason: "waiting_on_provider" };
const JONAH: QueueRow = { ...MARISOL, id: "note-2", patient_name: "Jonah Pike" };

describe("waiting on the provider", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue(page([MARISOL, JONAH]));
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getQueue).mockReset();
    vi.mocked(remindNotes).mockReset();
    router.replace.mockReset();
    search.value = "";
  });

  it("filters to requests asked more than 2 days ago", async () => {
    search.value = WAITING_VIEW;
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    fireEvent.click(screen.getByRole("combobox", { name: "Asked" }));
    fireEvent.click(screen.getByRole("option", { name: "More than 2 days" }));

    expect(router.replace).toHaveBeenLastCalledWith(`/queue?${WAITING_VIEW}&long_wait=1`, { scroll: false });
  });

  it("asks the server for the long waits only in the waiting view", async () => {
    search.value = `${WAITING_VIEW}&long_wait=1`;
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(getQueue).toHaveBeenLastCalledWith(expect.objectContaining({ reason: "waiting_on_provider", long_wait: true }), "");
    expect(screen.getByRole("combobox", { name: "Asked" })).toHaveTextContent("More than 2 days");
  });

  it("offers no long-wait filter outside the waiting view", async () => {
    search.value = "lane=coder&long_wait=1";
    vi.mocked(getQueue).mockResolvedValue(page([ROW]));
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(screen.queryByRole("combobox", { name: "Asked" })).not.toBeInTheDocument();
    expect(getQueue).toHaveBeenLastCalledWith(expect.objectContaining({ long_wait: undefined }), "");
  });

  it("reminds every selected note at once and says how many were skipped", async () => {
    search.value = WAITING_VIEW;
    vi.mocked(remindNotes).mockResolvedValue({ reminded: ["note-1"], skipped: ["note-2"] });
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Select Marisol Reyes" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Jonah Pike" }));

    fireEvent.click(screen.getByRole("button", { name: "Remind 2" }));

    await waitFor(() => expect(remindNotes).toHaveBeenCalledWith(["note-1", "note-2"]));
    expect(await screen.findByText("1 reminded · 1 skipped")).toBeInTheDocument();
  });

  it("does not offer to remind when a selected note is not waiting on the provider", async () => {
    vi.mocked(getQueue).mockResolvedValue(page([MARISOL, { ...ROW, id: "note-3", patient_name: "Ana Ruiz" }]));
    render(<QueueScreen />);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Select Marisol Reyes" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Ana Ruiz" }));

    expect(screen.queryByRole("button", { name: "Remind 2" })).not.toBeInTheDocument();
  });
});

describe("reminder wording", () => {
  it("leaves out the skipped part when nothing was skipped", () => {
    expect(QUEUE_TEXT.remindedMany(3, 0)).toBe("3 reminded");
    expect(QUEUE_TEXT.remindedMany(1_200, 4)).toBe("1,200 reminded · 4 skipped");
    expect(QUEUE_TEXT.remindAll("12")).toBe("Remind 12");
  });
});
