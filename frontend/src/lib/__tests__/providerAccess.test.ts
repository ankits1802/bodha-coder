import { describe, expect, it } from "vitest";
import { navFor } from "@/components/shared/sidebar/navItems";
import type { Role } from "@/lib/api/types";
import { canDo, canOpenPath, canReach, canSearch, hasTour, homeFor, isProvider, PRACTICE_ROLES, STAFF_ROLES, type SessionUser } from "@/lib/roles";

const PROVIDER: SessionUser = { role: "provider", billing_only: false };
const STAFF: readonly Role[] = ["admin", "coder", "cdi", "compliance", "biller", "viewer"];

describe("a provider account", () => {
  it("sees My notes and the inbox, and starts on My notes", () => {
    expect(navFor(PROVIDER).map((item) => item.key)).toEqual(["myNotes", "inbox"]);
    expect(navFor(PROVIDER).map((item) => item.href)).toEqual(["/my-notes", "/inbox"]);
    expect(homeFor(PROVIDER)).toBe("/my-notes");
    expect(isProvider(PROVIDER)).toBe(true);
  });

  it("opens only its notes, its inbox and its account", () => {
    for (const path of ["/my-notes", "/my-notes/note-1", "/inbox", "/account"]) {
      expect(canOpenPath(PROVIDER, path)).toBe(true);
    }
    for (const path of ["/today", "/queue", "/notes/note-1", "/upload", "/billing", "/insights", "/settings/setup", "/settings/team", "/compliance", "/help", "/training", "/my-notesx"]) {
      expect(canOpenPath(PROVIDER, path)).toBe(false);
    }
  });

  it("reaches no staff area, cannot search or act on notes, and gets no tour", () => {
    for (const area of ["today", "upload", "queue", "compliance", "billing", "insights", "settings", "help"] as const) {
      expect(canReach(PROVIDER, area)).toBe(false);
    }
    expect(canReach(PROVIDER, "account")).toBe(true);
    expect(canReach(PROVIDER, "inbox")).toBe(true);
    expect(canSearch(PROVIDER)).toBe(false);
    expect(canDo("provider", "sign")).toBe(false);
    expect(canDo("provider", "approve")).toBe(false);
    expect(hasTour(PROVIDER)).toBe(false);
  });
});

describe("staff accounts", () => {
  it("never see My notes and keep every path they had", () => {
    for (const role of STAFF) {
      const user: SessionUser = { role, billing_only: false };
      expect(navFor(user).map((item) => item.key)).not.toContain("myNotes");
      expect(canReach(user, "myNotes")).toBe(false);
      expect(canOpenPath(user, "/today")).toBe(true);
      expect(hasTour(user)).toBe(true);
    }
  });

  it("are the six practice roles, and two-step can be asked of providers too", () => {
    expect(STAFF_ROLES).toEqual(STAFF);
    expect(PRACTICE_ROLES).toEqual([...STAFF, "provider"]);
  });
});
