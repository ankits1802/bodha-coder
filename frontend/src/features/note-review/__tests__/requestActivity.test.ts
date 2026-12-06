import { describe, expect, it } from "vitest";
import type { AddendumRequestView } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { remindWaits, requestActivity } from "../requestActivity";

const SENT = "2026-12-03T15:00:00+00:00";
const DUE = "2026-12-06T15:00:00+00:00";

function request(changes: Partial<AddendumRequestView>): AddendumRequestView {
  return {
    id: "r-1",
    status: "sent",
    channel: "email",
    questions: [],
    answers: null,
    addendum_text: null,
    hold_claim: false,
    purpose: "questions",
    sent_by: "coder-1",
    asked_by: "coder-1",
    sent_at: SENT,
    answered_at: null,
    expires_at: DUE,
    extended: false,
    scheduled_at: null,
    emailed_at: null,
    reminders: 0,
    last_reminded_at: null,
    remind_after: null,
    opened_at: null,
    verified_at: null,
    cancelled_at: null,
    ...changes,
  };
}

describe("what the asker sees about a request", () => {
  it("says when a batched request will be emailed and its deadline", () => {
    const scheduled = "2026-12-04T15:00:00+00:00";
    expect(requestActivity(request({ scheduled_at: scheduled }))).toEqual([
      `Emails ${formatDateTime(scheduled)}`,
      `Answer by ${formatDateTime(DUE)}`,
    ]);
  });

  it("counts reminders and says whether the link was opened and verified", () => {
    const reminded = "2026-12-04T15:00:00+00:00";
    const facts = requestActivity(
      request({ emailed_at: SENT, reminders: 2, last_reminded_at: reminded, verified_at: reminded, extended: true }),
    );
    expect(facts).toEqual([
      `Emailed ${formatDateTime(SENT)}`,
      `2 reminders, last ${formatDateTime(reminded)}`,
      "Opened and verified",
      `Answer by ${formatDateTime(DUE)}, extended`,
    ]);
    expect(requestActivity(request({ emailed_at: SENT }))).toContain("Not opened yet");
    expect(requestActivity(request({ emailed_at: SENT, opened_at: SENT }))).toContain("Opened");
  });

  it("names the day a request was cancelled and nothing for an answered one", () => {
    expect(requestActivity(request({ status: "cancelled", cancelled_at: SENT }))).toEqual([`Cancelled ${formatDateTime(SENT)}`]);
    expect(requestActivity(request({ status: "answered" }))).toEqual([]);
  });

  it("holds Remind back until a day after the last email", () => {
    const now = new Date("2026-12-04T10:00:00+00:00");
    expect(remindWaits(request({ remind_after: "2026-12-04T15:00:00+00:00" }), now)).toBe(true);
    expect(remindWaits(request({ remind_after: "2026-12-04T09:00:00+00:00" }), now)).toBe(false);
    expect(remindWaits(request({}), now)).toBe(false);
  });
});
