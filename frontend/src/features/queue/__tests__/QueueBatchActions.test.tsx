import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getProviders, getVoidPreview, renameBatch, voidBatch } from "@/lib/api/uploads";
import { getQueue, getQueueBatches, getQueueFolders, getQueueViews } from "@/lib/api/work";
import { clearSession, setSession } from "@/lib/session/store";
import { QueueScreen } from "../QueueScreen";
import { BATCH, CODER, EARLIER_NOTES, NOVEMBER, ROW, batchToggleName, page } from "./fixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("folders=upload"),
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
vi.mock("@/lib/api/uploads", () => ({ getProviders: vi.fn(), getVoidPreview: vi.fn(), renameBatch: vi.fn(), voidBatch: vi.fn() }));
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

const ADMIN = { ...CODER, role: "admin" as const };
const PRIYA = BATCH.name;

async function openMenuItem(name: string) {
  const user = userEvent.setup();
  render(<QueueScreen />);
  await screen.findByRole("link", { name: "Marisol Reyes" });
  await user.click(screen.getByRole("button", { name: `Batch actions for ${PRIYA}` }));
  await user.click(screen.getByRole("menuitem", { name }));
  return user;
}

describe("a batch's actions", () => {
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
    vi.mocked(getQueueBatches).mockReset();
    vi.mocked(renameBatch).mockReset();
    vi.mocked(voidBatch).mockReset();
    vi.mocked(getVoidPreview).mockReset();
  });

  it("renames a batch from its menu, refuses an empty name and lists the batches again", async () => {
    vi.mocked(renameBatch).mockResolvedValue({ id: "run-1", name: "Monday rounds" });
    const user = await openMenuItem("Rename batch");
    const dialog = screen.getByRole("dialog", { name: "Rename Batch" });
    const field = within(dialog).getByLabelText("Name");
    expect(field).toHaveValue(PRIYA);

    await user.clear(field);
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getByText("Give the batch a name")).toBeInTheDocument();
    expect(renameBatch).not.toHaveBeenCalled();

    await user.type(field, "  Monday rounds ");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(renameBatch).toHaveBeenCalledWith("run-1", "Monday rounds");
    await waitFor(() => expect(getQueueBatches).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("offers a coder no void", async () => {
    const user = userEvent.setup();
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });
    await user.click(screen.getByRole("button", { name: `Batch actions for ${PRIYA}` }));
    expect(screen.getByRole("menuitem", { name: "Rename batch" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /^Void/ })).not.toBeInTheDocument();
  });

  it("lets an admin void every note of a batch the server will void, with a reason, and reports the outcome", async () => {
    setSession({ access_token: "token", user: ADMIN });
    const voided = Array.from({ length: 9 }, (_, index) => `note-${index}`);
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 9, approved: 0, kept: { reading: 1 } });
    vi.mocked(voidBatch).mockResolvedValue({ batch_id: "run-1", voided, already_voided: [], refused: [{ note_id: "note-9", reason: "reading" }] });
    const user = await openMenuItem("Void all 10 notes…");
    const dialog = screen.getByRole("dialog", { name: `Void ${PRIYA}?` });
    expect(dialog).toHaveTextContent("10 notes · uploaded 25 Nov by Priya Nair");
    expect(getVoidPreview).toHaveBeenCalledWith({ kind: "run", id: "run-1" });
    expect(await within(dialog).findByText("1 note is being read and will not be voided")).toBeInTheDocument();

    await user.click(within(dialog).getByRole("radio", { name: "Uploaded twice" }));
    await user.click(within(dialog).getByRole("button", { name: "Void 9 notes" }));

    expect(voidBatch).toHaveBeenCalledWith({ kind: "run", id: "run-1" }, "uploaded_twice");
    expect(await screen.findByText("9 notes voided")).toBeInTheDocument();
    expect(screen.getByText("1 note is being read and was not voided")).toBeInTheDocument();
  });

  it("offers nothing to rename or void on earlier notes", async () => {
    setSession({ access_token: "token", user: ADMIN });
    vi.mocked(getQueueBatches).mockResolvedValue([EARLIER_NOTES]);
    render(<QueueScreen />);
    await screen.findByRole("link", { name: "Marisol Reyes" });

    expect(screen.getByRole("button", { name: batchToggleName("Earlier notes") })).toHaveAttribute("aria-expanded", "true");
    expect(screen.queryByRole("button", { name: /^Batch actions/ })).not.toBeInTheDocument();
  });
});
