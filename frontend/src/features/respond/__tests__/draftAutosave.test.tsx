import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import type { RequestDraft } from "../answers";
import { AUTOSAVE_DELAY_MS, RETRY_SAVE_MS, useDraftAutosave, type ProviderChannel, type SessionHandle } from "../providerSession";
import { providerRequest } from "./requestFixture";

const REQUEST = providerRequest({ id: "r-1", questions: [] });
const EMPTY: RequestDraft = { answers: {}, wording: "" };
const TYPED: RequestDraft = { answers: {}, wording: "Seen for back pain" };

function autosaving(saveDraft: ProviderChannel["saveDraft"]) {
  const session: SessionHandle = { channel: { saveDraft } as ProviderChannel, onActivity: vi.fn(), reload: vi.fn() };
  return renderHook(({ draft }) => useDraftAutosave(session, REQUEST, draft), { initialProps: { draft: EMPTY } });
}

describe("saving a provider's answers", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("saves the last words when the page is left before the pause is over", () => {
    const saveDraft = vi.fn().mockResolvedValue({ preview: null });
    const { rerender, unmount } = autosaving(saveDraft);
    rerender({ draft: TYPED });
    expect(saveDraft).not.toHaveBeenCalled();

    unmount();

    expect(saveDraft).toHaveBeenCalledTimes(1);
    expect(saveDraft).toHaveBeenCalledWith("r-1", expect.objectContaining({ wording: "Seen for back pain" }));
  });

  it("tries again by itself after the connection failed", async () => {
    const saveDraft = vi.fn().mockRejectedValueOnce(new TypeError("Failed to fetch")).mockResolvedValue({ preview: "Seen for back pain" });
    const { result, rerender } = autosaving(saveDraft);
    rerender({ draft: TYPED });
    await act(() => vi.advanceTimersByTimeAsync(AUTOSAVE_DELAY_MS));
    expect(result.current.state).toBe("failed");

    await act(() => vi.advanceTimersByTimeAsync(RETRY_SAVE_MS));

    expect(saveDraft).toHaveBeenCalledTimes(2);
    expect(result.current.state).toBe("saved");
  });

  it("does not try again when the request is closed", async () => {
    const saveDraft = vi.fn().mockRejectedValue(new ApiError(409, "conflict", "this request is closed"));
    const { rerender } = autosaving(saveDraft);
    rerender({ draft: TYPED });
    await act(() => vi.advanceTimersByTimeAsync(AUTOSAVE_DELAY_MS + 10 * RETRY_SAVE_MS));
    expect(saveDraft).toHaveBeenCalledTimes(1);
  });
});
