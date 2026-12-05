import { describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import type { User } from "@/lib/api/types";
import { recordingKey } from "@/lib/usage/session";
import { accountMenuItems } from "../accountMenuItems";

vi.mock("@/lib/api/auth", () => ({ NEW_PRACTICE_PATH: "/practices/new" }));

const PROVIDER: User = {
  ...CODER,
  id: "user-9",
  name: "Elena Varga",
  role: "provider",
  practices: [{ id: "practice-1", name: "Lakeside Primary Care", role: "provider" }],
};
const HANDLERS = { open: vi.fn(), switchTo: vi.fn(), leave: vi.fn(), tour: vi.fn(), signOut: vi.fn() };

describe("a provider's account menu", () => {
  it("holds the account page, appearance and sign out, and nothing of the practice", () => {
    expect(accountMenuItems(PROVIDER, HANDLERS).map((item) => item.label)).toEqual(["Account", "Appearance", "Sign out"]);
  });

  it("keeps the full menu for staff", () => {
    const keys = accountMenuItems(CODER, HANDLERS).map((item) => item.key);
    expect(keys).toContain("tour");
    expect(keys).toContain("newPractice");
  });

  it("records no usage for a provider", () => {
    expect(recordingKey(PROVIDER)).toBeNull();
    expect(recordingKey(CODER)).toBe("user-1:practice-1");
  });
});
