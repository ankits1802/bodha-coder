import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { holdQueueSearch } from "@/lib/queueSearch";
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

const TYPED = "Reyes";

function addresses(): string {
  return [...router.replace.mock.calls, ...router.push.mock.calls].flat().map(String).join(" ");
}

describe("the queue's search text", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue(page([ROW]));
  });

  afterEach(() => {
    holdQueueSearch("");
    clearSession();
    search.value = "";
    vi.clearAllMocks();
  });

  it("asks for the rows, folders and batches with the typed text and never puts it in the address", async () => {
    search.value = "lane=coder&folder=2026-11";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    fireEvent.change(screen.getByRole("searchbox", { name: "Search" }), { target: { value: ` ${TYPED} ` } });

    await waitFor(() => expect(getQueue).toHaveBeenLastCalledWith(expect.objectContaining({ lane: "coder", folder: "2026-11" }), TYPED));
    expect(getQueueFolders).toHaveBeenLastCalledWith(expect.objectContaining({ lane: "coder" }), TYPED);
    expect(getQueueBatches).toHaveBeenLastCalledWith(expect.objectContaining({ lane: "coder" }), TYPED);
    expect(addresses()).not.toContain(TYPED);
  });

  it("links a note found by a search with a mark that it was searched, not with the text", async () => {
    holdQueueSearch(TYPED);
    search.value = "lane=coder&folder=2026-11";
    render(<QueueScreen />);

    const link = await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(link).toHaveAttribute("href", "/notes/note-1?lane=coder&folders=month&folder=2026-11&searched=1");
    expect(screen.getByRole("searchbox", { name: "Search" })).toHaveValue(TYPED);
  });

  it("takes the text out of an older link that carried it in the address", async () => {
    search.value = `lane=coder&search=${TYPED}`;
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(router.replace).toHaveBeenCalledWith("/queue?lane=coder", { scroll: false });
    expect(getQueue).not.toHaveBeenCalledWith(expect.anything(), TYPED);
  });
});
