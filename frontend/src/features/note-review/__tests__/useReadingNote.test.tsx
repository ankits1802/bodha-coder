import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { READING_POLL_MS } from "@/hooks/useWhileReading";
import { getNoteState } from "@/lib/api/notes";
import { useReadingNote } from "../useReadingNote";

vi.mock("@/lib/api/notes", () => ({ getNoteState: vi.fn() }));

describe("a note Bodha is still reading", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("asks how the reading goes and loads the note once it is read", async () => {
    vi.mocked(getNoteState).mockResolvedValueOnce({ status: "reading" }).mockResolvedValueOnce({ status: "ready" });
    const reload = vi.fn();
    const { unmount } = renderHook(() => useReadingNote("note-1", "queued", reload));

    await vi.advanceTimersByTimeAsync(READING_POLL_MS);
    expect(getNoteState).toHaveBeenCalledWith("note-1");
    expect(reload).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(READING_POLL_MS);
    expect(reload).toHaveBeenCalledTimes(1);
    unmount();
  });

  it("asks nothing about a note that is already read", async () => {
    const { unmount } = renderHook(() => useReadingNote("note-1", "ready", vi.fn()));
    await vi.advanceTimersByTimeAsync(READING_POLL_MS * 3);
    expect(getNoteState).not.toHaveBeenCalled();
    unmount();
  });
});
