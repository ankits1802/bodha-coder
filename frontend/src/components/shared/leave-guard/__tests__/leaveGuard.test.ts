import { afterEach, describe, expect, it, vi } from "vitest";
import { holdPage, letPageGo, mayLeave, mayLeaveOn } from "../leaveGuard";

let releases: (() => void)[] = [];

afterEach(() => {
  releases.forEach((release) => release());
  releases = [];
});

describe("a page held by two unsaved parts", () => {
  it("asks the latest question, and the earlier one again once the later part lets go", () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    const first = holdPage("First?");
    const second = holdPage("Second?");
    releases = [first, second];

    expect(mayLeave()).toBe(false);
    second();
    expect(mayLeave()).toBe(false);
    first();
    expect(mayLeave()).toBe(true);

    expect(ask.mock.calls).toEqual([["Second?"], ["First?"]]);
  });

  it("asks once for one press, however many parts listen for it", () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
    releases = [holdPage("Leave?")];
    const press = new Event("click");

    expect([mayLeaveOn(press), mayLeaveOn(press)]).toEqual([true, true]);

    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("lets every part go when the person leaves", () => {
    const [first, second] = [vi.fn(), vi.fn()];
    releases = [holdPage("First?", first), holdPage("Second?", second)];

    letPageGo();

    expect([first.mock.calls.length, second.mock.calls.length]).toEqual([1, 1]);
  });
});
