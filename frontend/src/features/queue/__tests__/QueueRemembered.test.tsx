import { cleanup, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Provider } from "@/lib/api/types";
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

const SAVED = `bodha.queue.${CODER.practice?.id}.${CODER.id}`;
const ELENA = { id: "provider-1", name: "Elena Varga" } as Provider;

describe("the grouping the queue remembers", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
    vi.mocked(getQueue).mockResolvedValue(page([ROW]));
  });

  afterEach(() => {
    cleanup();
    clearSession();
    vi.mocked(getQueue).mockReset();
    router.replace.mockReset();
    search.value = "";
    window.localStorage.clear();
  });

  it("comes back with a Today link that names only a lane, and nothing else remembered does", async () => {
    window.localStorage.setItem(SAVED, "lane=approve&assigned=me&folders=week");
    search.value = "lane=coder";
    render(<QueueScreen />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/queue?lane=coder&folders=week", { scroll: false }));
    expect(router.replace).toHaveBeenCalledTimes(1);
    expect(window.localStorage.getItem(SAVED)).toBe("lane=approve&assigned=me&folders=week");
  });
  it("comes back with an Upload complete or Being read link, which names only the batch", async () => {
    window.localStorage.setItem(SAVED, "folders=upload");
    search.value = "batch=run-1";
    render(<QueueScreen />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/queue?batch=run-1&folders=upload", { scroll: false }));
  });
  it("brings back every remembered filter when the address names nothing", async () => {
    window.localStorage.setItem(SAVED, "lane=approve&folders=week");
    render(<QueueScreen />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/queue?lane=approve&folders=week", { scroll: false }));
  });
  it("gives way to a link that names visit months, as a note's way back does, and remembers months", async () => {
    window.localStorage.setItem(SAVED, "folders=week");
    search.value = "folders=month&folder=2026-11";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(router.replace).not.toHaveBeenCalled();
    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ folder: "2026-11" }), "");
    expect(window.localStorage.getItem(SAVED)).toBe("folders=month");
  });

  it("remembers each practice's filters apart, so another practice's provider never comes back", async () => {
    vi.mocked(getProviders).mockResolvedValue([ELENA]);
    search.value = "provider_id=provider-1";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });
    cleanup();
    router.replace.mockClear();

    setSession({ access_token: "token", user: { ...CODER, practice: CODER.practice && { ...CODER.practice, id: "practice-2", name: "Hillside Family Care" } } });
    search.value = "";
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(router.replace).not.toHaveBeenCalled();
  });

  it("lets go of a provider who is no longer among the practice's providers", async () => {
    vi.mocked(getProviders).mockResolvedValue([ELENA]);
    search.value = "lane=coder&provider_id=provider-gone";
    render(<QueueScreen />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/queue?lane=coder", { scroll: false }));
  });
});
