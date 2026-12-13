import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { holdsFocus, useFindingFocus } from "../useFindingFocus";

function row(key: string): HTMLElement {
  const item = document.createElement("li");
  item.setAttribute("data-finding-key", key);
  item.innerHTML = `<span role="radio" tabindex="0">Accept</span><div role="group"><input type="radio" name="reason" value="documentation"></div>`;
  document.body.append(item);
  return item;
}

describe("finding focus", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    vi.restoreAllMocks();
  });

  it("knows when focus is already inside a row, and not on the row itself", () => {
    const visit = row("em");
    const reason = visit.querySelector<HTMLInputElement>("input")!;
    expect(holdsFocus(visit)).toBe(false);
    reason.focus();
    expect(holdsFocus(visit)).toBe(true);
    visit.tabIndex = -1;
    visit.focus();
    expect(holdsFocus(visit)).toBe(false);
  });

  it("leaves focus in a reason picker that opened before the move's frame came", () => {
    Element.prototype.scrollIntoView = vi.fn();
    let frame: FrameRequestCallback = () => undefined;
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
      frame = callback;
      return 1;
    });
    const visit = row("em");
    row("dx");
    const { result } = renderHook(() => useFindingFocus(["em", "dx"]));
    act(() => result.current.step(1));
    act(() => result.current.step(-1));
    const reason = visit.querySelector<HTMLInputElement>("input")!;
    reason.focus();
    act(() => frame(0));
    expect(document.activeElement).toBe(reason);
  });

  it("moves focus to the row's decision when focus is elsewhere", () => {
    Element.prototype.scrollIntoView = vi.fn();
    let frame: FrameRequestCallback = () => undefined;
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
      frame = callback;
      return 1;
    });
    const visit = row("em");
    const other = row("dx");
    const { result } = renderHook(() => useFindingFocus(["em", "dx"]));
    act(() => result.current.step(1));
    act(() => result.current.step(-1));
    other.querySelector<HTMLElement>('[role="radio"]')!.focus();
    act(() => frame(0));
    expect(document.activeElement).toBe(visit.querySelector('[role="radio"]'));
  });
});
