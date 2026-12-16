import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { retryNote } from "@/lib/api/notes";
import { getProviders } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, NOVEMBER, ROW, page } from "./fixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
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
  remindNotes: vi.fn(),
  remindProvider: vi.fn(),
  reopenNotes: vi.fn(),
  retryFailedNotes: vi.fn(),
  retryNote: vi.fn(),
  voidNotes: vi.fn(),
}));

describe("a queue row", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getProviders).mockResolvedValue([]);
    vi.mocked(getQueueViews).mockResolvedValue({ builtin: [], saved: [] });
    vi.mocked(getQueueBatches).mockResolvedValue([BATCH]);
    vi.mocked(getQueueFolders).mockResolvedValue({ folders: [NOVEMBER] });
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getQueue).mockReset();
    vi.mocked(retryNote).mockReset();
  });

  it("leads its suggestion with the visit code in a dark chip, then one diagnosis and how many more", async () => {
    vi.mocked(getQueue).mockResolvedValue(page([{ ...ROW, visit_code: "99308", suggested: ["E11.65", "99308", "I10"] }]));
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    const cell = screen.getByText("99308").parentElement as HTMLElement;
    expect(Array.from(cell.children).map((chip) => chip.textContent)).toEqual(["99308", "E11.65", "+1"]);
    expect(screen.getByText("99308")).toHaveClass("bg-inverse");
    expect(screen.getByText("E11.65")).not.toHaveClass("bg-inverse");
  });

  it("says why a note could not be read and reads it again on request", async () => {
    vi.mocked(getQueue).mockResolvedValue(page([{ ...ROW, status: "failed", lane: null, lane_reason: null, level_group: null, failure: "timed out" }]));
    vi.mocked(retryNote).mockResolvedValue({ id: "note-1", status: "queued" } as Awaited<ReturnType<typeof retryNote>>);
    render(<QueueScreen />);

    expect(await screen.findByText("Couldn't read · timed out")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Read again, Marisol Reyes" }));

    await waitFor(() => expect(retryNote).toHaveBeenCalledWith("note-1"));
    expect(await screen.findByText("1 sent to be read again")).toBeInTheDocument();
  });
});
