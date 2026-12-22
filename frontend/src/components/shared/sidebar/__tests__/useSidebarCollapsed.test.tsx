import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useSidebarCollapsed } from "../useSidebarCollapsed";

function windowUnder1280(narrow: boolean): void {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: narrow && query === "(max-width: 79.99rem)", media: query }));
}

describe("the sidebar's first state", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  it("starts collapsed on a tablet and open on a PC", () => {
    windowUnder1280(true);
    expect(renderHook(() => useSidebarCollapsed()).result.current.collapsed).toBe(true);
    windowUnder1280(false);
    expect(renderHook(() => useSidebarCollapsed()).result.current.collapsed).toBe(false);
  });

  it("keeps the person's own choice on every size", () => {
    windowUnder1280(true);
    const first = renderHook(() => useSidebarCollapsed());
    act(() => first.result.current.toggle());
    expect(renderHook(() => useSidebarCollapsed()).result.current.collapsed).toBe(false);
  });
});
