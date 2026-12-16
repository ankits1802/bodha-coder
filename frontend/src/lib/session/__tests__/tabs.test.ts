import { describe, expect, it, vi } from "vitest";
import { TABS_CHANNEL, otherTabs, type TabNews } from "@/lib/session/tabs";

describe("news between tabs", () => {
  it("reaches the other tabs and never the tab that sent it", async () => {
    const elsewhere = new BroadcastChannel(TABS_CHANNEL);
    const heardElsewhere = vi.fn();
    elsewhere.addEventListener("message", (event: MessageEvent<TabNews>) => heardElsewhere(event.data));
    const heardHere = vi.fn();
    const stop = otherTabs.hear(heardHere);
    try {
      otherTabs.tell({ kind: "active", at: 1_000 });
      elsewhere.postMessage({ kind: "session", user: null, practice: null, idle: true });

      await vi.waitFor(() => expect(heardElsewhere).toHaveBeenCalledWith({ kind: "active", at: 1_000 }));
      await vi.waitFor(() => expect(heardHere).toHaveBeenCalledWith({ kind: "session", user: null, practice: null, idle: true }));
      expect(heardHere).toHaveBeenCalledTimes(1);
    } finally {
      stop();
      elsewhere.close();
    }
  });

  it("passes on nothing that is not news of a session or of activity", async () => {
    const elsewhere = new BroadcastChannel(TABS_CHANNEL);
    const heard = vi.fn();
    const stop = otherTabs.hear(heard);
    try {
      elsewhere.postMessage({ kind: "something else" });
      elsewhere.postMessage({ kind: "active", at: 2_000 });

      await vi.waitFor(() => expect(heard).toHaveBeenCalledTimes(1));
      expect(heard).toHaveBeenCalledWith({ kind: "active", at: 2_000 });
    } finally {
      stop();
      elsewhere.close();
    }
  });
});
