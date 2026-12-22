import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { currentToast, runToastAction } from "@/components/shared/toast/toastStore";
import { ApiError } from "@/lib/api/errors";
import { approveNotes, reopenNotes } from "@/lib/api/notes";
import { useQueueActions } from "../useQueueActions";

vi.mock("@/lib/api/notes", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/notes")>()),
  approveNotes: vi.fn(),
  reopenNotes: vi.fn(),
}));

describe("undoing a bulk approval", () => {
  it("says why it did not work after the queue is left", async () => {
    vi.mocked(approveNotes).mockResolvedValue({ approved: ["note-1"] });
    vi.mocked(reopenNotes).mockRejectedValue(new ApiError(409, "conflict", "this note was exported"));
    const { result, unmount } = renderHook(() => useQueueActions(vi.fn()));
    await act(() => result.current.approveSelected([{ id: "note-1", analysis_id: "analysis-1" }]));
    expect(currentToast()?.message).toBe("1 approved");

    unmount();
    runToastAction();

    await waitFor(() => expect(currentToast()?.message).toBe("This note was exported"));
  });
});
