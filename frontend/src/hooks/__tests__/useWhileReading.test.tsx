import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { READING_POLL_MS, useWhileReading } from "../useWhileReading";

describe("the project page while notes are read", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("refreshes on its own while reading and stops once reading ends", () => {
    const refresh = vi.fn();
    const { rerender, unmount } = renderHook(({ reading }) => useWhileReading(reading, refresh), { initialProps: { reading: true } });

    vi.advanceTimersByTime(READING_POLL_MS * 2);
    expect(refresh).toHaveBeenCalledTimes(2);

    rerender({ reading: false });
    vi.advanceTimersByTime(READING_POLL_MS * 3);
    expect(refresh).toHaveBeenCalledTimes(2);
    unmount();
  });
});
