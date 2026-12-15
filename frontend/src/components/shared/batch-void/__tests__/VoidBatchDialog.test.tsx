import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { getVoidPreview, voidBatch } from "@/lib/api/uploads";
import { VoidBatchDialog } from "../VoidBatchDialog";

vi.mock("@/lib/api/uploads", () => ({ getVoidPreview: vi.fn(), voidBatch: vi.fn() }));

const BATCH = { target: { kind: "run", id: "run-1" }, title: "Void Casey's batch · 14 Dec?", facts: "12 notes · uploaded 14 Dec by Casey Lin" } as const;

function openDialog() {
  const onVoided = vi.fn();
  render(<VoidBatchDialog batch={BATCH} onClose={vi.fn()} onVoided={onVoided} />);
  return { user: userEvent.setup(), onVoided };
}

describe("the void dialog's count", () => {
  beforeEach(() => {
    vi.mocked(getVoidPreview).mockReset();
    vi.mocked(voidBatch).mockReset();
  });

  it("counts only the notes the server will void and says why the notes being read or waiting on the provider stay", async () => {
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 9, approved: 0, kept: { reading: 2, provider_request: 1 } });
    openDialog();

    expect(await screen.findByRole("button", { name: "Void 9 notes" })).toBeEnabled();
    expect(getVoidPreview).toHaveBeenCalledWith({ kind: "run", id: "run-1" });
    expect(screen.getByText("2 notes are being read and will not be voided")).toBeInTheDocument();
    expect(screen.getByText("1 note has an open provider request and will not be voided")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Void 12 notes" })).not.toBeInTheDocument();
  });

  it("says how many notes are approved and will go, and how many are exported and will stay", async () => {
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 5, approved: 2, kept: { exported: 1 } });
    openDialog();

    expect(await screen.findByText("1 note is already exported and will not be voided")).toBeInTheDocument();
    expect(screen.getByText("2 notes are approved and will be voided")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Void 5 notes" })).toBeEnabled();
  });

  it("offers nothing to void when every note is kept", async () => {
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 0, approved: 0, kept: { exported: 2 } });
    openDialog();

    expect(await screen.findByText("2 notes are already exported and will not be voided")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Void 0 notes" })).toBeDisabled();
    expect(screen.queryByText(/approved/)).not.toBeInTheDocument();
  });

  it("offers no void until the count arrives, and offers to count again when it cannot", async () => {
    vi.mocked(getVoidPreview).mockRejectedValueOnce(new ApiError(503, "unavailable", "the server is busy")).mockResolvedValueOnce({ voidable: 12, approved: 0, kept: {} });
    const { user } = openDialog();

    expect(screen.getByRole("button", { name: "Void notes" })).toBeDisabled();
    expect(await screen.findByText("The server is busy")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("button", { name: "Void 12 notes" })).toBeEnabled();
    expect(getVoidPreview).toHaveBeenCalledTimes(2);
  });

  it("voids the batch it was opened for with the reason chosen", async () => {
    vi.mocked(getVoidPreview).mockResolvedValue({ voidable: 12, approved: 0, kept: {} });
    const outcome = { batch_id: "run-1", voided: ["note-1"], already_voided: [], refused: [] };
    vi.mocked(voidBatch).mockResolvedValue(outcome);
    const { user, onVoided } = openDialog();

    await user.click(screen.getByRole("radio", { name: "Wrong provider or date" }));
    await user.click(await screen.findByRole("button", { name: "Void 12 notes" }));

    expect(voidBatch).toHaveBeenCalledWith({ kind: "run", id: "run-1" }, "wrong_provider_or_date");
    expect(onVoided).toHaveBeenCalledWith(outcome);
  });
});
