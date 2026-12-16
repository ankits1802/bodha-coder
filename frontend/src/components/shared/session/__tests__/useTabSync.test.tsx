import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { reloadPage, replacePage } from "@/lib/openPage";
import { otherTabs, type TabNews } from "@/lib/session/tabs";
import { useTabSync } from "../useTabSync";

vi.mock("@/lib/openPage", () => ({ reloadPage: vi.fn(), replacePage: vi.fn() }));
vi.mock("@/lib/session/tabs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/session/tabs")>()),
  otherTabs: { tell: vi.fn(), hear: vi.fn() },
}));

function listen(): (news: TabNews) => void {
  const listeners: ((news: TabNews) => void)[] = [];
  vi.mocked(otherTabs.hear).mockImplementation((listener) => {
    listeners.push(listener);
    return () => listeners.splice(listeners.indexOf(listener), 1);
  });
  return (news) => {
    for (const listener of [...listeners]) listener(news);
  };
}

describe("tabs that share one session", () => {
  it("tells the other tabs which person and practice the tab holds", () => {
    listen();
    renderHook(() => useTabSync(CODER));

    expect(otherTabs.tell).toHaveBeenCalledWith({ kind: "session", user: "user-1", practice: "practice-1", idle: false });
  });

  it("reloads once another tab holds another practice or person, and not for news of its own session", () => {
    const news = listen();
    renderHook(() => useTabSync(CODER));

    news({ kind: "session", user: "user-1", practice: "practice-1", idle: false });
    expect(reloadPage).not.toHaveBeenCalled();

    news({ kind: "session", user: "user-1", practice: "practice-2", idle: false });
    news({ kind: "session", user: "user-2", practice: "practice-1", idle: false });
    expect(reloadPage).toHaveBeenCalledTimes(2);
  });

  it("leaves for sign-in at once when another tab signs out for inactivity", () => {
    const news = listen();
    renderHook(() => useTabSync(CODER));

    news({ kind: "session", user: null, practice: null, idle: true });

    expect(replacePage).toHaveBeenCalledWith("/sign-in?reason=idle");
    expect(reloadPage).not.toHaveBeenCalled();
  });

  it("listens to nothing while signed out", () => {
    const news = listen();
    renderHook(() => useTabSync(null));

    news({ kind: "session", user: "user-2", practice: "practice-1", idle: false });

    expect(otherTabs.tell).not.toHaveBeenCalled();
    expect(reloadPage).not.toHaveBeenCalled();
  });
});
