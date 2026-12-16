import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, NOVEMBER, OCTOBER, ROW, batchToggleName, page } from "./fixtures";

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

describe("the queue in visit months", () => {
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

  it("groups by visit month by default, opens the newest month and asks for its rows only", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(getQueueFolders).toHaveBeenCalledWith(expect.objectContaining({ by: undefined }), "");
    expect(screen.getByRole("combobox", { name: "Group by" })).toHaveTextContent("Visit month");
    expect(toggle("November 2026")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("November 2026")).toHaveTextContent("10 notes · 8 ready · 1 reading · 1 couldn't read");
    expect(toggle("October 2026")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("October 2026")).toHaveTextContent("3 notes · 3 reading");
    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ folder: "2026-11" }), "");
    expect(getQueue).not.toHaveBeenCalledWith(expect.objectContaining({ folder: "2026-10" }));
    expect(screen.getByText("13 notes in 2 months")).toBeInTheDocument();
  });
  it("reviews the next note of a month and offers no batch menu on a folder", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(screen.getByRole("link", { name: "Review this month, November 2026" })).toHaveAttribute("href", "/notes/note-1?folders=month&folder=2026-11");
    expect(screen.queryByRole("link", { name: "Review this month, October 2026" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Batch actions for November 2026" })).not.toBeInTheDocument();
  });
  it("opens the month the address names, as the back link from a note does", async () => {
    search.value = "folder=2026-10";
    render(<QueueScreen />);
    await waitFor(() => expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ folder: "2026-10" }), ""));
    expect(toggle("October 2026")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("November 2026")).toHaveAttribute("aria-expanded", "false");
  });
  it("opens the newest month when the month the address names is not listed", async () => {
    search.value = "folder=2025-01";
    render(<QueueScreen />);
    await waitFor(() => expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ folder: "2026-11" }), ""));
    expect(getQueue).not.toHaveBeenCalledWith(expect.objectContaining({ folder: "2025-01" }));
    expect(toggle("November 2026")).toHaveAttribute("aria-expanded", "true");
  });
  it("folds the open month in place and opens another through the address", async () => {
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    fireEvent.click(toggle("November 2026"));
    expect(toggle("November 2026")).toHaveAttribute("aria-expanded", "false");
    expect(router.replace).not.toHaveBeenCalled();

    fireEvent.click(toggle("October 2026"));
    expect(router.replace).toHaveBeenLastCalledWith("/queue?folders=month&folder=2026-10", { scroll: false });
  });
});
