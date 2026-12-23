import { describe, expect, it } from "vitest";
import type { InboxEntry } from "@/lib/api/types";
import { inboxMeta, inboxSentence, inboxTarget, pageWithRead } from "../inboxModel";
import { inboxEntry, inboxPage } from "./inboxFixtures";

function sentence(change: Partial<InboxEntry>): string {
  return inboxSentence(inboxEntry(change));
}

describe("inbox sentences", () => {
  it("says what happened for each kind, with who did it", () => {
    expect(sentence({ kind: "provider_answered", payload: { questions: 3 } })).toBe("Elena Varga answered 3 questions");
    expect(sentence({ kind: "provider_answered", payload: { questions: 1 } })).toBe("Elena Varga answered 1 question");
    expect(sentence({ kind: "level_disagreed" })).toBe("Elena Varga answered a visit level you approved, and it is back for review");
    expect(sentence({ kind: "request_expired", actor_name: "Bodha", payload: { purpose: "questions" } })).toBe("A provider request expired");
    expect(sentence({ kind: "request_expired", actor_name: "Bodha", payload: { purpose: "level_change" } })).toBe("A visit level request expired");
    expect(sentence({ kind: "mentioned", actor_name: "Priya Nair", payload: { comment_id: "c-1", on: "note" } })).toBe("Priya Nair mentioned you");
    expect(sentence({ kind: "training_assigned", actor_name: "Ana Ruiz", payload: { run_id: "run-1", notes: 4 } })).toBe(
      "Ana Ruiz assigned you 4 training notes",
    );
    expect(sentence({ kind: "payment_failed", actor_name: "Bodha", payload: { access_until: "2026-12-08" } })).toBe(
      "Payment failed. Access continues until 8 Dec 2026",
    );
    expect(sentence({ kind: "plan_ending", actor_name: "Bodha", payload: { ends_on: "2026-12-01" } })).toBe("The plan ends on 1 Dec 2026");
    expect(sentence({ kind: "compliance_returned", actor_name: "Ruth Cole", payload: {} })).toBe("Ruth Cole returned a note");
    expect(sentence({ kind: "compliance_returned", actor_name: "Ruth Cole", payload: { reason: "level_not_supported" } })).toBe(
      "Ruth Cole returned a note: Level not supported",
    );
    expect(sentence({ kind: "join_requested", actor_name: "Dana Fox", note_id: null, payload: { request_id: "r-1" } })).toBe(
      "Dana Fox asked to join",
    );
    expect(sentence({ kind: "claim_rejected", actor_name: "Bodha", payload: { source: "277CA", claims: 1 } })).toBe("A claim was rejected");
    expect(sentence({ kind: "claim_rejected", actor_name: "Bodha", note_id: null, payload: { source: "999", claims: 3 } })).toBe(
      "3 claims were rejected",
    );
    expect(sentence({ kind: "provider_requests", actor_name: "Lakeside", note_id: null, payload: { notes: 1 } })).toBe("1 note needs you");
    expect(sentence({ kind: "provider_requests", actor_name: "Lakeside", note_id: null, payload: { notes: 3 } })).toBe("3 notes need you");
  });

  it("names the patient and the visit day only when the note is known", () => {
    expect(inboxMeta(inboxEntry({}))).toBe("Marisol Reyes · 25 Nov");
    expect(inboxMeta(inboxEntry({ patient_name: null, service_date: null }))).toBeNull();
  });
});

describe("inbox targets", () => {
  it("opens the note, its history for a mention, training or the plan", () => {
    expect(inboxTarget(inboxEntry({ kind: "provider_answered" }))).toBe("/notes/note-1");
    expect(inboxTarget(inboxEntry({ kind: "mentioned" }))).toBe("/notes/note-1?history=1");
    expect(inboxTarget(inboxEntry({ kind: "training_assigned", note_id: null }))).toBe("/training");
    expect(inboxTarget(inboxEntry({ kind: "payment_failed", note_id: null }))).toBe("/settings/plan");
    expect(inboxTarget(inboxEntry({ kind: "plan_ending", note_id: null }))).toBe("/settings/plan");
    expect(inboxTarget(inboxEntry({ kind: "join_requested", note_id: null }))).toBe("/settings/team");
    expect(inboxTarget(inboxEntry({ kind: "claim_rejected", note_id: null }))).toBe("/billing");
    expect(inboxTarget(inboxEntry({ kind: "claim_rejected" }))).toBe("/billing");
    expect(inboxTarget(inboxEntry({ kind: "provider_requests", note_id: null, patient_name: null }))).toBe("/my-notes");
    expect(inboxTarget(inboxEntry({ kind: "files_to_split", note_id: null, patient_name: null }))).toBe("/upload");
    expect(inboxTarget(inboxEntry({ kind: "level_disagreed", note_id: null }))).toBeNull();
  });
});

describe("pageWithRead", () => {
  it("marks the opened unread items read with the count the server gave, and keeps when earlier items were read", () => {
    const page = inboxPage([inboxEntry({ id: "a" }), inboxEntry({ id: "b" }), inboxEntry({ id: "c", read_at: "2026-11-27T16:00:00Z" })], 2);
    const read = pageWithRead(page, (entry) => entry.id !== "b", 1, "2026-11-28T09:00:00Z");
    expect(read.unread).toBe(1);
    expect(read.items.map((entry) => entry.read_at)).toEqual(["2026-11-28T09:00:00Z", null, "2026-11-27T16:00:00Z"]);
    expect(page.items[0]?.read_at).toBeNull();
  });
});
