import { fireEvent, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, LATE_NOVEMBER, NEW_YEAR_WEEK, NOVEMBER, OCTOBER, ROW, batchToggleName, page } from "./fixtures";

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

function toggle(name: string): HTMLElement {
  return screen.getByRole("button", { name: batchToggleName(name) });
}

async function chooseGrouping(name: string): Promise<void> {
  fireEvent.click(screen.getByRole("combobox", { name: "Group by" }));
  fireEvent.click(await screen.findByRole("option", { name }));
}

describe("grouping the queue", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockClear();
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER, OCTOBER] });
    vi.mocked(getQueue).mockResolvedValue(page([ROW]));
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getQueue).mockReset();
    router.replace.mockReset();
    search.value = "";
    window.localStorage.clear();
  });

  it("names weeks by their days, across a year too, and keeps the grouping on the note links", async () => {
    search.value = "folders=week";
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NEW_YEAR_WEEK, LATE_NOVEMBER] });
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(getQueueFolders).toHaveBeenCalledWith(expect.objectContaining({ by: "week" }), "");
    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ folder: "2026-12-28" }), "");
    expect(toggle("Dec 28, 2026 – Jan 3, 2027")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("Nov 23 – 29, 2026")).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("link", { name: "Review this week, Dec 28, 2026 – Jan 3, 2027" })).toHaveAttribute("href", "/notes/note-7?folders=week&folder=2026-12-28");
    expect(screen.getByRole("link", { name: "Marisol Reyes" })).toHaveAttribute("href", "/notes/note-1?folders=week&folder=2026-12-28");
    expect(screen.getByText("10 notes in 2 weeks")).toBeInTheDocument();
  });
  it("switching the grouping clears the open folder, the batch and the page", async () => {
    search.value = "lane=coder&folder=2026-10&batch=run-1&offset=50";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    await chooseGrouping("Visit week");
    expect(router.replace).toHaveBeenLastCalledWith("/queue?lane=coder&folders=week", { scroll: false });
    await chooseGrouping("Upload");
    expect(router.replace).toHaveBeenLastCalledWith("/queue?lane=coder&folders=upload", { scroll: false });
  });
  it("writes visit month into the address, so a remembered grouping cannot take its place", async () => {
    search.value = "folders=week&folder=2026-11-23";
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [LATE_NOVEMBER] });
    render(<QueueScreen />);
    await screen.findByRole("button", { name: batchToggleName("Nov 23 – 29, 2026") });

    await chooseGrouping("Visit month");
    expect(router.replace).toHaveBeenLastCalledWith("/queue?folders=month", { scroll: false });
  });
  it("keeps the Batch filter in folder mode and asks for folders of that batch", async () => {
    search.value = "batch=run-1";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(getQueueFolders).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-1" }), "");
    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-1", folder: "2026-11" }), "");
    expect(screen.getByRole("combobox", { name: "Batch" })).toHaveTextContent(BATCH.name);
    expect(screen.getByRole("link", { name: "Marisol Reyes" })).toHaveAttribute("href", "/notes/note-1?folders=month&folder=2026-11&batch=run-1");
    expect(screen.queryByText("That batch has no notes in this view")).not.toBeInTheDocument();
  });
  it("says so when the Batch filter leaves no folder", async () => {
    search.value = "folders=week&batch=run-gone";
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [] });
    render(<QueueScreen />);

    expect(await screen.findByText("That batch has no notes in this view")).toBeInTheDocument();
    expect(getQueueFolders).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-gone", by: "week" }), "");
  });
  it("asks for no folders when grouped by upload", async () => {
    search.value = "folders=upload";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(getQueueFolders).not.toHaveBeenCalled();
    expect(toggle(BATCH.name)).toHaveAttribute("aria-expanded", "true");
    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ batch: "run-1" }), "");
  });
});
