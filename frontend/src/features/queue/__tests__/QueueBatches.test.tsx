import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, NOVEMBER, READING_BATCH, ROW, batchToggleName, page } from "./fixtures";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
const UPLOAD = "folders=upload";
const search = vi.hoisted(() => ({ value: "folders=upload" }));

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

const PRIYA = BATCH.name;
const ADAM = READING_BATCH.name;

function toggle(name: string): HTMLElement {
  return screen.getByRole("button", { name: batchToggleName(name) });
}

describe("the queue grouped by upload", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([READING_BATCH, BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue(page([ROW]));
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getQueue).mockReset();
    router.replace.mockReset();
    search.value = UPLOAD;
    window.localStorage.clear();
  });

  it("heads each batch with its counts, opens the newest one with notes to review and asks for its rows only", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(toggle(PRIYA)).toHaveAttribute("aria-expanded", "true");
    expect(toggle(PRIYA)).toHaveTextContent("10 notes · 8 ready · 1 reading · 1 couldn't read");
    expect(toggle(ADAM)).toHaveAttribute("aria-expanded", "false");
    expect(toggle(ADAM)).toHaveTextContent("2 notes · 2 reading");
    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-1" }), "");
    expect(getQueue).not.toHaveBeenCalledWith(expect.objectContaining({ batch: "run-3" }));
    expect(screen.getByText("12 notes in 2 batches")).toBeInTheDocument();
  });

  it("opens the batch the address names, as the back link from a note does", async () => {
    search.value = `${UPLOAD}&batch=run-3`;
    render(<QueueScreen />);
    await waitFor(() => expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-3" }), ""));
    expect(toggle(ADAM)).toHaveAttribute("aria-expanded", "true");
    expect(toggle(PRIYA)).toHaveAttribute("aria-expanded", "false");
  });

  it("opens no batch and says so when the batch the address names has no notes in this view", async () => {
    search.value = `${UPLOAD}&lane=approve&batch=run-gone`;
    const ready = { ...ROW, lane: "approve" as const, lane_reason: null };
    vi.mocked(getQueue).mockImplementation(async (query) => page(query.batch === "run-gone" ? [] : [ready]));
    render(<QueueScreen />);

    expect(await screen.findByText("That batch has no notes in this view")).toBeInTheDocument();
    await waitFor(() => expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-gone" }), ""));
    expect(getQueue).not.toHaveBeenCalledWith(expect.objectContaining({ batch: "run-1" }));
    expect(toggle(PRIYA)).toHaveAttribute("aria-expanded", "false");
    expect(toggle(ADAM)).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("link", { name: "Marisol Reyes" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Approve all/ })).not.toBeInTheDocument();
  });

  it("folds the open batch in place and opens another through the address", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    fireEvent.click(toggle(PRIYA));
    expect(toggle(PRIYA)).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table", { name: "Notes waiting for review" })).not.toBeInTheDocument();
    expect(router.replace).not.toHaveBeenCalled();

    fireEvent.click(toggle(ADAM));
    expect(router.replace).toHaveBeenLastCalledWith(`/queue?${UPLOAD}&batch=run-3`, { scroll: false });
  });

  it("reviews the next note of a batch and chooses a batch from the filters", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(screen.getByRole("link", { name: `Review this batch, ${PRIYA}` })).toHaveAttribute("href", `/notes/note-1?${UPLOAD}&batch=run-1`);
    expect(screen.queryByRole("link", { name: `Review this batch, ${ADAM}` })).not.toBeInTheDocument();
    const filter = screen.getByRole("combobox", { name: "Batch" });
    expect(filter).toHaveTextContent("Every batch");
    fireEvent.click(filter);
    fireEvent.click(screen.getByRole("option", { name: PRIYA }));
    expect(router.replace).toHaveBeenLastCalledWith(`/queue?${UPLOAD}&batch=run-1`, { scroll: false });
  });
});
