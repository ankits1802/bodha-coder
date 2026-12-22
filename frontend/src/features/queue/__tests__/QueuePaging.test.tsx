import { render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { QueueRow } from "@/lib/api/types";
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

function rows(count: number): QueueRow[] {
  return Array.from({ length: count }, (_, index) => ({ ...ROW, id: `note-${index + 1}`, patient_name: `Patient ${index + 1}` }));
}

describe("paging through a folder", () => {
  beforeEach(() => {
    router.replace.mockClear();
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
  });

  afterEach(() => {
    clearSession();
    search.value = "";
  });

  it("offers no next page once every note of a folder of exactly fifty is shown", async () => {
    search.value = "folder=2026-11";
    vi.mocked(getQueue).mockResolvedValue({ ...page(rows(50)), total: 50 });
    render(<QueueScreen />);

    await screen.findByRole("link", { name: "Patient 50" });
    expect(screen.queryByRole("button", { name: "Next" })).not.toBeInTheDocument();
  });

  it("shows the range and Next while more notes wait on later pages", async () => {
    search.value = "folder=2026-11";
    vi.mocked(getQueue).mockResolvedValue({ ...page(rows(50)), total: 60 });
    render(<QueueScreen />);

    await screen.findByRole("link", { name: "Patient 50" });
    expect(screen.getByText("1–50 of 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
  });

  it("keeps Previous on an empty page and steps back to the last page with notes", async () => {
    search.value = "folder=2026-11&offset=100";
    vi.mocked(getQueue).mockResolvedValue({ ...page([]), total: 60 });
    render(<QueueScreen />);

    expect(await screen.findByRole("button", { name: "Previous" })).toBeEnabled();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/queue?folder=2026-11&offset=50", { scroll: false }));
  });

  it("opens a note with the page, sort and filters the queue shows", async () => {
    search.value = "folder=2026-11&assigned=me&sort=impact&offset=50";
    vi.mocked(getQueue).mockResolvedValue({ ...page(rows(10)), total: 60 });
    render(<QueueScreen />);

    expect(await screen.findByRole("link", { name: "Patient 1" })).toHaveAttribute("href", "/notes/note-1?folders=month&folder=2026-11&assigned=me&sort=impact&offset=50");
  });

  it("steps back to the first page once the folder has no note left", async () => {
    search.value = "folder=2026-11&offset=50";
    vi.mocked(getQueue).mockResolvedValue({ ...page([]), total: 0 });
    render(<QueueScreen />);

    expect(await screen.findByRole("button", { name: "Previous" })).toBeEnabled();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/queue?folder=2026-11", { scroll: false }));
  });
});
