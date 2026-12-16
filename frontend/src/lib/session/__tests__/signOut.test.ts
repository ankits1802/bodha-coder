import { describe, expect, it, vi } from "vitest";
import { replacePage } from "@/lib/openPage";
import { signOut } from "@/lib/session/signOut";
import { otherTabs } from "@/lib/session/tabs";

vi.mock("@/lib/api/auth", () => ({ logout: vi.fn(() => Promise.resolve()) }));
vi.mock("@/lib/openPage", () => ({ replacePage: vi.fn() }));
vi.mock("@/lib/session/tabs", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/session/tabs")>()),
  otherTabs: { tell: vi.fn(), hear: vi.fn() },
}));

describe("signing out", () => {
  it("tells every other tab to leave at once when the session ends for inactivity", async () => {
    await signOut("idle");

    expect(otherTabs.tell).toHaveBeenCalledWith({ kind: "session", user: null, practice: null, idle: true });
    expect(replacePage).toHaveBeenCalledWith("/sign-in?reason=idle");
  });

  it("tells every other tab when the person signs out", async () => {
    await signOut();

    expect(otherTabs.tell).toHaveBeenCalledWith({ kind: "session", user: null, practice: null, idle: false });
    expect(replacePage).toHaveBeenCalledWith("/sign-in");
  });
});
