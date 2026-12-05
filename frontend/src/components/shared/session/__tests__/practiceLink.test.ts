import { describe, expect, it } from "vitest";
import type { User } from "@/lib/api/types";
import { linkedPractice } from "../practiceLink";

const USER = {
  practice: { id: "staff-practice" },
  practices: [
    { id: "staff-practice", name: "Harbor", role: "admin" },
    { id: "provider-practice", name: "Lakeside", role: "provider" },
  ],
} as unknown as Pick<User, "practice" | "practices">;

describe("linkedPractice", () => {
  it("names a practice the person belongs to but is not in", () => {
    expect(linkedPractice(USER, "?practice=provider-practice")).toBe("provider-practice");
  });

  it("asks for nothing when the link names the current practice, another practice or none", () => {
    expect(linkedPractice(USER, "?practice=staff-practice")).toBeNull();
    expect(linkedPractice(USER, "?practice=someone-elses")).toBeNull();
    expect(linkedPractice(USER, "")).toBeNull();
  });
});
