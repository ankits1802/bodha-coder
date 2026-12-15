import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import type { UploadedBatch } from "@/lib/api/types";
import { getPlaces, getUploadHistory, getVoidPreview, voidBatch } from "@/lib/api/uploads";
import { clearSession, setSession } from "@/lib/session/store";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { RecentUploads } from "../components/RecentUploads";

const navigation = vi.hoisted(() => ({ push: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/upload",
  useRouter: () => ({ replace: vi.fn(), push: navigation.push }),
}));

vi.mock("@/lib/api/uploads", () => ({ getUploadHistory: vi.fn(), getPlaces: vi.fn(), voidBatch: vi.fn(), getVoidPreview: vi.fn() }));

const ADMIN = { ...CODER, role: "admin" as const };
const TARGET = { kind: "upload", id: "batch-2" } as const;
const ALL_TWELVE = { voidable: 12, approved: 0, kept: {} };
const BATCH: UploadedBatch = {
  id: "batch-2",
  run_id: "run-2",
  project_id: null,
  provider_name: "Elena Varga",
  service_date: "2026-11-25",
  place_code: "11",
  visit_type: "Established patient",
  uploaded_by: "Casey Coder",
  created_at: "2026-12-09T12:00:00Z",
  counts: { ready: 10, failed: 2 },
};

async function openVoidDialog() {
  const user = userEvent.setup();
  render(<RecentUploads refresh={0} />);
  await user.click(await screen.findByRole("button", { name: "Actions for Elena Varga, 25 Nov" }));
  await user.click(screen.getByRole("menuitem", { name: "Void batch…" }));
  return { user, dialog: screen.getByRole("dialog", { name: "Void the batch of 25 Nov?" }) };
}

describe("voiding a batch from Recent uploads", () => {
  beforeEach(() => {
    navigation.push.mockReset();
    vi.mocked(getUploadHistory).mockReset();
    vi.mocked(voidBatch).mockReset();
    vi.mocked(getVoidPreview).mockReset();
    vi.mocked(getVoidPreview).mockResolvedValue(ALL_TWELVE);
    vi.mocked(getPlaces).mockResolvedValue([{ code: "11", name: "Office" }]);
    vi.mocked(getUploadHistory).mockResolvedValue({ items: [BATCH], total: 1, offset: 0, page_size: 50 });
    setSession({ access_token: "token", user: ADMIN });
  });

  afterEach(() => clearSession());

  it("names the batch, asks for a reason and reports what was voided and what was refused", async () => {
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 11, approved: 0, kept: { provider_request: 1 } });
    vi.mocked(voidBatch).mockResolvedValue({
      batch_id: "batch-2",
      voided: Array.from({ length: 11 }, (_, index) => `note-${index}`),
      already_voided: [],
      refused: [{ note_id: "note-11", reason: "provider_request" }],
    });
    const { user, dialog } = await openVoidDialog();

    expect(dialog).toHaveTextContent("Elena Varga · 12 notes · uploaded 9 Dec by Casey Coder");
    expect(getVoidPreview).toHaveBeenCalledWith(TARGET);
    expect(within(dialog).getByRole("radio", { name: "Uploaded by mistake" })).toBeChecked();
    await user.click(within(dialog).getByRole("radio", { name: "Uploaded twice" }));
    await user.click(await within(dialog).findByRole("button", { name: "Void 11 notes" }));

    expect(voidBatch).toHaveBeenCalledWith(TARGET, "uploaded_twice");
    expect(await screen.findByText("11 notes voided")).toBeInTheDocument();
    expect(screen.getByText("1 note has an open provider request and was not voided")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => expect(getUploadHistory).toHaveBeenCalledTimes(2));
  });

  it("says how many notes are exported, leaves them out and reports them", async () => {
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 5, approved: 2, kept: { exported: 1 } });
    vi.mocked(getUploadHistory).mockResolvedValue({ items: [{ ...BATCH, counts: { ready: 3, approved: 2, exported: 1 } }], total: 1, offset: 0, page_size: 50 });
    vi.mocked(voidBatch).mockResolvedValue({
      batch_id: "batch-2",
      voided: ["note-1", "note-2", "note-3", "note-4", "note-5"],
      already_voided: [],
      refused: [{ note_id: "note-6", reason: "exported" }],
    });
    const { user, dialog } = await openVoidDialog();

    expect(dialog).toHaveTextContent("Elena Varga · 6 notes · uploaded 9 Dec by Casey Coder");
    expect(await within(dialog).findByText("1 note is already exported and will not be voided")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Void 5 notes" }));

    expect(await screen.findByText("5 notes voided")).toBeInTheDocument();
    expect(screen.getByText("1 note is already exported and was not voided")).toBeInTheDocument();
  });

  it("dates the upload on the practice's day, as its batch is named", async () => {
    vi.mocked(getUploadHistory).mockResolvedValue({ items: [{ ...BATCH, created_at: "2026-12-10T03:30:00Z" }], total: 1, offset: 0, page_size: 50 });
    const { dialog } = await openVoidDialog();

    expect(dialog).toHaveTextContent("Elena Varga · 12 notes · uploaded 9 Dec by Casey Coder");
  });

  it("says so when the batch was already voided", async () => {
    vi.mocked(voidBatch).mockResolvedValue({ batch_id: "batch-2", voided: [], already_voided: ["note-1"], refused: [] });
    const { user, dialog } = await openVoidDialog();

    await user.click(await within(dialog).findByRole("button", { name: "Void 12 notes" }));

    expect(await screen.findByText("This batch is already voided")).toBeInTheDocument();
    expect(voidBatch).toHaveBeenCalledWith(TARGET, "uploaded_by_mistake");
  });

  it("keeps the dialog open with the server's reason when the void is refused", async () => {
    vi.mocked(voidBatch).mockRejectedValue(new ApiError(404, "not_found", "batch not found"));
    const { user, dialog } = await openVoidDialog();

    await user.click(await within(dialog).findByRole("button", { name: "Void 12 notes" }));

    expect(await within(dialog).findByText("Batch not found")).toBeInTheDocument();
    expect(screen.queryByText(/voided$/)).not.toBeInTheDocument();
  });

  it("opens the batch in the review queue from the same menu", async () => {
    const user = userEvent.setup();
    render(<RecentUploads refresh={0} />);
    await user.click(await screen.findByRole("button", { name: "Actions for Elena Varga, 25 Nov" }));
    await user.click(screen.getByRole("menuitem", { name: "Open in the review queue" }));
    expect(navigation.push).toHaveBeenCalledWith("/queue?batch=run-2");
  });

  it("offers no batch actions to anyone but an admin", async () => {
    setSession({ access_token: "token", user: CODER });
    render(<RecentUploads refresh={0} />);
    expect(await screen.findByText("Casey Coder")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Actions for/ })).not.toBeInTheDocument();
  });
});
