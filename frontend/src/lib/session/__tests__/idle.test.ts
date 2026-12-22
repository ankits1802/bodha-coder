import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HEAR_TABS_MS, reportWorking, startIdleTimer } from "@/lib/session/idle";
import type { TabLink, TabNews } from "@/lib/session/tabs";

const MINUTE = 60_000;

function press(target: EventTarget = window): void {
  target.dispatchEvent(new KeyboardEvent("keydown", { key: "a" }));
}

function twoTabs(): [TabLink, TabLink] {
  const listening = [new Set<(news: TabNews) => void>(), new Set<(news: TabNews) => void>()];
  const link = (own: number): TabLink => ({
    tell: (news) => {
      for (const listener of listening[1 - own] ?? []) listener(news);
    },
    hear: (listener) => {
      listening[own]?.add(listener);
      return () => listening[own]?.delete(listener);
    },
  });
  return [link(0), link(1)];
}

describe("idle sign-out timer", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("signs out once the limit passes without activity", () => {
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 15, onIdle });

    vi.advanceTimersByTime(15 * MINUTE + HEAR_TABS_MS - 1);
    expect(onIdle).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(onIdle).toHaveBeenCalledTimes(1);
    stop();
  });

  it("restarts the countdown on activity", () => {
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 15, onIdle });

    vi.advanceTimersByTime(10 * MINUTE);
    press();
    vi.advanceTimersByTime(10 * MINUTE);
    expect(onIdle).not.toHaveBeenCalled();
    vi.advanceTimersByTime(5 * MINUTE + HEAR_TABS_MS);
    expect(onIdle).toHaveBeenCalledTimes(1);
    stop();
  });

  it("counts work the page reports, such as notes being sent, as activity", () => {
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 15, onIdle });

    for (let minute = 0; minute < 40; minute += 5) {
      vi.advanceTimersByTime(5 * MINUTE);
      reportWorking();
    }
    expect(onIdle).not.toHaveBeenCalled();
    vi.advanceTimersByTime(15 * MINUTE + HEAR_TABS_MS);
    expect(onIdle).toHaveBeenCalledTimes(1);
    stop();
  });

  it("does not let late activity extend an expired session", () => {
    let clock = 1_000_000;
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 5, onIdle, now: () => clock });

    clock += 6 * MINUTE;
    press();
    press();
    vi.advanceTimersByTime(HEAR_TABS_MS);

    expect(onIdle).toHaveBeenCalledTimes(1);
    stop();
  });

  it("fires only once and stops listening afterwards", () => {
    const onIdle = vi.fn();
    startIdleTimer({ minutes: 5, onIdle });

    vi.advanceTimersByTime(5 * MINUTE + HEAR_TABS_MS);
    press();
    vi.advanceTimersByTime(30 * MINUTE);

    expect(onIdle).toHaveBeenCalledTimes(1);
  });

  it("keeps every tab signed in while the person works in any one of them", () => {
    const [workingTab, restingTab] = twoTabs();
    const working = new EventTarget();
    const workingIdle = vi.fn();
    const restingIdle = vi.fn();
    const stops = [
      startIdleTimer({ minutes: 15, onIdle: workingIdle, target: working, tabs: workingTab }),
      startIdleTimer({ minutes: 15, onIdle: restingIdle, target: new EventTarget(), tabs: restingTab }),
    ];

    for (let minute = 0; minute < 40; minute += 5) {
      vi.advanceTimersByTime(5 * MINUTE);
      press(working);
    }
    expect(restingIdle).not.toHaveBeenCalled();
    vi.advanceTimersByTime(15 * MINUTE + HEAR_TABS_MS - 1);
    expect(workingIdle).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(workingIdle).toHaveBeenCalledTimes(1);
    expect(restingIdle).not.toHaveBeenCalled();
    for (const stop of stops) stop();
  });

  it("does not let late activity in one expired tab keep another signed in", () => {
    const [lateTab, idleTab] = twoTabs();
    const late = new EventTarget();
    let clock = 1_000_000;
    const now = () => clock;
    const lateIdle = vi.fn();
    const otherIdle = vi.fn();
    const stops = [
      startIdleTimer({ minutes: 5, onIdle: lateIdle, target: late, now, tabs: lateTab }),
      startIdleTimer({ minutes: 5, onIdle: otherIdle, target: new EventTarget(), now, tabs: idleTab }),
    ];

    clock += 6 * MINUTE;
    press(late);
    vi.advanceTimersByTime(5 * MINUTE + HEAR_TABS_MS);

    expect(lateIdle).toHaveBeenCalledTimes(1);
    expect(otherIdle).toHaveBeenCalledTimes(1);
    for (const stop of stops) stop();
  });

  it("keeps a tab that slept signed in when its first news is that the person is working elsewhere", () => {
    const [workingTab, sleptTab] = twoTabs();
    let clock = 1_000_000;
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 15, onIdle, target: new EventTarget(), now: () => clock, tabs: sleptTab });

    clock += 20 * MINUTE;
    workingTab.tell({ kind: "active", at: clock - 2_000 });
    vi.advanceTimersByTime(HEAR_TABS_MS);

    expect(onIdle).not.toHaveBeenCalled();
    stop();
  });

  it("hears the waiting news before an overdue timer signs out, oldest news first", () => {
    const [workingTab, sleptTab] = twoTabs();
    let clock = 1_000_000;
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 15, onIdle, target: new EventTarget(), now: () => clock, tabs: sleptTab });

    clock += 40 * MINUTE;
    vi.advanceTimersByTime(15 * MINUTE);
    workingTab.tell({ kind: "active", at: clock - 20 * MINUTE });
    expect(onIdle).not.toHaveBeenCalled();
    workingTab.tell({ kind: "active", at: clock - 2_000 });
    vi.advanceTimersByTime(HEAR_TABS_MS);

    expect(onIdle).not.toHaveBeenCalled();
    stop();
  });

  it("signs out a tab that slept when the only news waiting is older than the limit", () => {
    const [otherTab, sleptTab] = twoTabs();
    let clock = 1_000_000;
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 15, onIdle, target: new EventTarget(), now: () => clock, tabs: sleptTab });

    clock += 40 * MINUTE;
    otherTab.tell({ kind: "active", at: clock - 20 * MINUTE });
    vi.advanceTimersByTime(HEAR_TABS_MS);

    expect(onIdle).toHaveBeenCalledTimes(1);
    stop();
  });

  it("never fires after it is stopped", () => {
    const onIdle = vi.fn();
    const stop = startIdleTimer({ minutes: 5, onIdle });

    stop();
    vi.advanceTimersByTime(30 * MINUTE);

    expect(onIdle).not.toHaveBeenCalled();
  });
});
