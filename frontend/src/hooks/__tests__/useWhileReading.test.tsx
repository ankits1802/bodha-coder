import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { holdRemote } from "../remoteCache";
import { READING_POLL_MS, useWhileReading } from "../useWhileReading";

function hideTab(hidden: boolean): void {
  Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
  document.dispatchEvent(new Event("visibilitychange"));
}

describe("the project page while notes are read", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => {
    vi.useRealTimers();
    hideTab(false);
  });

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

  it("asks nothing while the tab is hidden and asks again as soon as it shows", () => {
    const refresh = vi.fn();
    const { unmount } = renderHook(() => useWhileReading(true, refresh));

    hideTab(true);
    vi.advanceTimersByTime(READING_POLL_MS * 4);
    expect(refresh).not.toHaveBeenCalled();

    hideTab(false);
    expect(refresh).toHaveBeenCalledTimes(1);
    unmount();
  });

  it("waits for the last read to answer before asking again", async () => {
    let answer: (value: string) => void = () => undefined;
    const refresh = vi.fn(() => {
      holdRemote("project-while-reading", () => new Promise<string>((resolve) => (answer = resolve)), 0);
    });
    const { unmount } = renderHook(() => useWhileReading(true, refresh));

    await vi.advanceTimersByTimeAsync(READING_POLL_MS * 3);
    expect(refresh).toHaveBeenCalledTimes(1);

    answer("read");
    await vi.advanceTimersByTimeAsync(READING_POLL_MS);
    expect(refresh).toHaveBeenCalledTimes(2);
    unmount();
  });
});
