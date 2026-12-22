import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { startKeepAlive } from "@/lib/session/keepAlive";

const MINUTE = 60_000;

function press(): void {
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "a" }));
}

describe("keeping a session in use alive", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renews at most every five minutes, and only while the person is using the page", () => {
    const renew = vi.fn(() => Promise.resolve(true));
    const stop = startKeepAlive({ renew });

    vi.advanceTimersByTime(5 * MINUTE - 1);
    press();
    expect(renew).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    press();
    press();
    expect(renew).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(60 * MINUTE);
    expect(renew).toHaveBeenCalledTimes(1);
    press();
    expect(renew).toHaveBeenCalledTimes(2);
    stop();
  });

  it("stops listening and ignores a renewal that fails", () => {
    const renew = vi.fn(() => Promise.reject(new Error("offline")));
    const stop = startKeepAlive({ renew });

    vi.advanceTimersByTime(5 * MINUTE);
    press();
    stop();
    vi.advanceTimersByTime(5 * MINUTE);
    press();

    expect(renew).toHaveBeenCalledTimes(1);
  });
});
