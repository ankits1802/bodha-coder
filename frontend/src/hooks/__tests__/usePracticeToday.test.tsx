import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { clearSession, setSession } from "@/lib/session/store";
import { usePracticeToday } from "../usePracticeToday";

describe("the practice's today", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    setSession({ access_token: "token", user: CODER });
  });

  afterEach(() => {
    vi.useRealTimers();
    clearSession();
  });

  it("moves to the new day when a tab left open overnight is shown again", () => {
    vi.setSystemTime(new Date("2026-12-22T23:00:00Z"));
    const { result } = renderHook(() => usePracticeToday());
    expect(result.current).toBe("2026-12-22");

    vi.setSystemTime(new Date("2026-12-23T14:00:00Z"));
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    expect(result.current).toBe("2026-12-23");
  });
});
