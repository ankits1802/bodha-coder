import { describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { openPage } from "@/lib/openPage";
import { enterPractice } from "@/lib/session/practiceEntry";
import { otherTabs } from "@/lib/session/tabs";

vi.mock("@/lib/openPage", () => ({ openPage: vi.fn() }));
vi.mock("@/lib/session/tabs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/session/tabs")>()),
  otherTabs: { tell: vi.fn(), hear: vi.fn() },
}));

describe("entering a practice", () => {
  it("tells the other tabs which practice the session holds before opening it", () => {
    enterPractice({ access_token: "token", user: CODER });

    expect(otherTabs.tell).toHaveBeenCalledWith({ kind: "session", user: "user-1", practice: "practice-1", idle: false });
    expect(openPage).toHaveBeenCalledWith("/today");
    const told = vi.mocked(otherTabs.tell).mock.invocationCallOrder[0] ?? Infinity;
    const opened = vi.mocked(openPage).mock.invocationCallOrder[0] ?? -Infinity;
    expect(told).toBeLessThan(opened);
  });

  it("tells no tab anything while two-step sign-in is still owed", () => {
    enterPractice({ mfa: "verify", mfa_token: "mfa-token" });

    expect(otherTabs.tell).not.toHaveBeenCalled();
    expect(openPage).toHaveBeenCalledWith("/sign-in#mfa=mfa-token&setup=0");
  });
});
