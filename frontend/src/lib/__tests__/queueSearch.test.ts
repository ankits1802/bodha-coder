import { afterEach, describe, expect, it } from "vitest";
import { heldQueueSearch, holdQueueSearch, searchTag } from "@/lib/queueSearch";
import { COMPLETE_TIER } from "@/lib/api/__tests__/serviceTier";
import type { User } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";

const PRACTICE = {
  id: "practice-1",
  name: "Lakeside Primary Care",
  checks: { em: true, icd: true, cdi: true, audit: true, mips: false, hcc: false },
  ...COMPLETE_TIER,
  can_send_texts: true,
  idle_minutes: 15,
  time_zone: "America/Chicago",
  ask_lower_acceptance: true,
  ask_raise_approval: false,
};
const CODER: User = { id: "user-1", name: "Priya Nair", email: "priya@example.com", role: "coder", billing_only: false, practice: PRACTICE, practices: [] };
const ELSEWHERE: User = { ...CODER, practice: { ...PRACTICE, id: "practice-2" } };

describe("the queue search the tab holds", () => {
  afterEach(() => {
    holdQueueSearch("");
    clearSession();
  });

  it("is let go when another person or practice holds the session, or the session ends", () => {
    setSession({ access_token: "token", user: CODER });
    holdQueueSearch("Reyes");
    expect(heldQueueSearch().text).toBe("Reyes");

    setSession({ access_token: "token", user: ELSEWHERE });
    expect(heldQueueSearch().text).toBe("");

    holdQueueSearch("Pike");
    clearSession();
    expect(heldQueueSearch().text).toBe("");
  });

  it("names a new search apart from the last in cache keys, and no search not at all", () => {
    holdQueueSearch("Reyes");
    const first = searchTag(heldQueueSearch());
    holdQueueSearch("Pike");
    const second = searchTag(heldQueueSearch());
    holdQueueSearch("");

    expect(first).not.toBe(second);
    expect(first).not.toContain("Reyes");
    expect(searchTag(heldQueueSearch())).toBe("");
  });
});
