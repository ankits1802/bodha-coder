import { describe, expect, it } from "vitest";
import { canOpenPath, canReach, hasNoPractice, hasTour, homeFor, type SessionUser } from "@/lib/roles";

const INVITEE: SessionUser = { role: "invitee", billing_only: false };

describe("invitee access", () => {
  it("keeps a person who has only invitations on the Account page", () => {
    expect(homeFor(INVITEE)).toBe("/account");
    expect(canOpenPath(INVITEE, "/account")).toBe(true);
    expect(canOpenPath(INVITEE, "/today")).toBe(false);
    expect(canOpenPath(INVITEE, "/settings/team")).toBe(false);
    expect(canOpenPath(INVITEE, "/organizations/org-1")).toBe(false);
    expect(canReach(INVITEE, "account")).toBe(true);
    expect(canReach(INVITEE, "today")).toBe(false);
    expect(hasNoPractice(INVITEE)).toBe(true);
    expect(hasNoPractice({ role: "coder", billing_only: false })).toBe(false);
  });

  it("lets a person without a practice start a new one", () => {
    expect(canOpenPath(INVITEE, "/practices/new")).toBe(true);
    expect(canOpenPath(INVITEE, "/practices")).toBe(false);
  });

  it("saves the practice tour for after the person joins a practice", () => {
    expect(hasTour(INVITEE)).toBe(false);
    expect(hasTour({ role: "coder", billing_only: false })).toBe(true);
  });
});
