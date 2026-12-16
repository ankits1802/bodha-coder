import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useCheckoutReturn } from "../useCheckoutReturn";

vi.mock("@/lib/api/client", () => ({ refreshSession: vi.fn(() => Promise.resolve(true)), endSession: vi.fn() }));

describe("coming back from checkout", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("asks for the plan again until the subscription shows", () => {
    const reload = vi.fn();
    const { rerender, unmount } = renderHook(({ subscribed }) => useCheckoutReturn({ done: true, billingOnly: false, subscribed, reload }), {
      initialProps: { subscribed: false },
    });
    vi.advanceTimersByTime(12_000);
    expect(reload).toHaveBeenCalledTimes(3);

    rerender({ subscribed: true });
    vi.advanceTimersByTime(40_000);
    expect(reload).toHaveBeenCalledTimes(3);
    unmount();
  });

  it("stops asking after eight tries when no subscription shows", () => {
    const reload = vi.fn();
    const { unmount } = renderHook(() => useCheckoutReturn({ done: true, billingOnly: false, subscribed: false, reload }));
    vi.advanceTimersByTime(120_000);
    expect(reload).toHaveBeenCalledTimes(8);
    unmount();
  });
});
