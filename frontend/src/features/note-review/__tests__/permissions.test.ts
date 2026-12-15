import { describe, expect, it } from "vitest";
import type { AddendumRequestView, NoteDetail, NoteStatus } from "@/lib/api/types";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { readAgainReason, reviewPermissions, withPracticeLimits } from "../permissions";
import { finding, noteDetail } from "./fixtures";

function detail(status: NoteStatus, read = true): NoteDetail {
  return { note: { status, lane: null }, findings: [], requests: [], analysis: read ? {} : null } as unknown as NoteDetail;
}

describe("reviewPermissions", () => {
  it("lets admins, coders and billers set the payor until the note is exported", () => {
    expect(reviewPermissions("biller", detail("approved")).setPayer).toBe(true);
    expect(reviewPermissions("coder", detail("ready")).setPayer).toBe(true);
    expect(reviewPermissions("admin", detail("queued")).setPayer).toBe(true);
    expect(reviewPermissions("biller", detail("exported")).setPayer).toBe(false);
    expect(reviewPermissions("biller", detail("voided")).setPayer).toBe(false);
    expect(reviewPermissions("viewer", detail("ready")).setPayer).toBe(false);
    expect(reviewPermissions("compliance", detail("ready")).setPayer).toBe(false);
  });

  it("lets an approver reopen an approved note but not an exported one", () => {
    expect(reviewPermissions("coder", detail("approved")).reopen).toBe(true);
    expect(reviewPermissions("coder", detail("exported")).reopen).toBe(false);
    expect(reviewPermissions("biller", detail("approved")).reopen).toBe(false);
  });

  it("offers to read again only a note that could not be read", () => {
    expect(reviewPermissions("coder", detail("failed")).retry).toBe(true);
    expect(reviewPermissions("coder", detail("ready")).retry).toBe(false);
  });

  it("offers to read a ready note again only when its payor changed since the read, to those who may retry", () => {
    const changed = (status: NoteStatus) => ({ ...detail(status), analysis: { payer_changed: true } }) as unknown as NoteDetail;
    expect(reviewPermissions("coder", changed("ready")).readAgain).toBe(true);
    expect(reviewPermissions("admin", changed("ready")).readAgain).toBe(true);
    expect(reviewPermissions("biller", changed("ready")).readAgain).toBe(false);
    expect(reviewPermissions("coder", changed("approved")).readAgain).toBe(false);
    expect(reviewPermissions("coder", detail("ready")).readAgain).toBe(false);
    expect(reviewPermissions("coder", detail("ready", false)).readAgain).toBe(false);
  });

  it("offers to read a ready note again when it was read with an older prompt, under the same roles", () => {
    const outdated = (status: NoteStatus) => ({ ...detail(status), analysis: { payer_changed: false, outdated: true } }) as unknown as NoteDetail;
    expect(reviewPermissions("coder", outdated("ready")).readAgain).toBe(true);
    expect(reviewPermissions("biller", outdated("ready")).readAgain).toBe(false);
    expect(reviewPermissions("coder", outdated("approved")).readAgain).toBe(false);
    expect(readAgainReason(outdated("ready"))).toBe("prompt");
    expect(readAgainReason({ analysis: { payer_changed: true, outdated: true } } as unknown as NoteDetail)).toBe("payer");
    expect(readAgainReason(detail("ready"))).toBeNull();
  });

  it("offers to read a ready note again when its visit level was not read, after a payor, prompt or note code change", () => {
    const unread = (status: NoteStatus, payer = false) =>
      ({ ...detail(status), analysis: { payer_changed: payer, outdated: false, code_in_note: false, failed_sections: ["em"] } }) as unknown as NoteDetail;
    const otherPart = { ...detail("ready"), analysis: { payer_changed: false, failed_sections: ["diagnoses"] } } as unknown as NoteDetail;
    expect(readAgainReason(unread("ready"))).toBe("level");
    expect(readAgainReason(unread("ready", true))).toBe("payer");
    expect(readAgainReason(otherPart)).toBeNull();
    expect(reviewPermissions("coder", unread("ready")).readAgain).toBe(true);
    expect(reviewPermissions("biller", unread("ready")).readAgain).toBe(false);
    expect(reviewPermissions("coder", unread("approved")).readAgain).toBe(false);
  });

  it("offers to read a ready note again when its text states a visit code it was not given, after a payor or prompt change", () => {
    const withCode = (outdated: boolean) => ({ ...detail("ready"), analysis: { payer_changed: false, outdated, code_in_note: true } }) as unknown as NoteDetail;
    expect(readAgainReason(withCode(false))).toBe("billed");
    expect(readAgainReason(withCode(true))).toBe("prompt");
    expect(reviewPermissions("coder", withCode(false)).readAgain).toBe(true);
    expect(reviewPermissions("biller", withCode(false)).readAgain).toBe(false);
  });

  it("lets a coder void only a note Bodha never read and an admin any note not being read", () => {
    expect(reviewPermissions("coder", detail("queued", false)).voidNote).toBe(true);
    expect(reviewPermissions("coder", detail("failed", false)).voidNote).toBe(true);
    expect(reviewPermissions("coder", detail("failed", true)).voidNote).toBe(false);
    expect(reviewPermissions("coder", detail("ready")).voidNote).toBe(false);
    expect(reviewPermissions("admin", detail("exported")).voidNote).toBe(true);
    expect(reviewPermissions("admin", detail("reading")).voidNote).toBe(false);
    expect(reviewPermissions("admin", detail("voided")).voidNote).toBe(false);
    expect(reviewPermissions("cdi", detail("queued", false)).voidNote).toBe(false);
  });

  it("lets only an admin restore a voided note", () => {
    expect(reviewPermissions("admin", detail("voided")).restore).toBe(true);
    expect(reviewPermissions("coder", detail("voided")).restore).toBe(false);
    expect(reviewPermissions("admin", detail("ready")).restore).toBe(false);
  });

  it("lets uploaders change the visit type until the note is approved", () => {
    expect(reviewPermissions("coder", detail("approved")).editVisitType).toBe(false);
    expect(reviewPermissions("admin", detail("failed")).editVisitType).toBe(true);
    expect(reviewPermissions("admin", detail("voided")).editVisitType).toBe(false);
  });

  it("counts only the open questions no sent request covers, and offers Ask for addendum with or without them", () => {
    const stage = finding({ kind: "cdi_query", key: "cdiq-1", action: "ask", code_before: null, choice: "ask", allowed: ["ask", "skip"] });
    const laterality = finding({ ...stage, key: "cdiq-2" });
    const sent = { status: "sent", questions: [{ key: "cdiq-1" }] } as AddendumRequestView;
    expect(askableQuestions([stage, laterality], [sent]).map((item) => item.key)).toEqual(["cdiq-2"]);
    expect(reviewPermissions("coder", noteDetail([stage], { requests: [sent] })).ask).toBe(true);
    expect(reviewPermissions("coder", noteDetail([])).ask).toBe(true);
    expect(reviewPermissions("biller", noteDetail([stage])).ask).toBe(false);
    expect(reviewPermissions("coder", detail("approved")).ask).toBe(false);
  });

  it("lets compliance, not the coder, ask the provider about a note waiting for compliance", () => {
    const stage = finding({ kind: "cdi_query", key: "cdiq-1", action: "ask", code_before: null, choice: "ask", allowed: ["ask", "skip"] });
    const waiting = noteDetail([stage], { note: { id: "note-1", status: "ready", lane: "compliance" } as never });
    expect(reviewPermissions("compliance", waiting).ask).toBe(true);
    expect(reviewPermissions("admin", waiting).ask).toBe(true);
    expect(reviewPermissions("coder", waiting).ask).toBe(false);
    expect(reviewPermissions("cdi", waiting).ask).toBe(false);
    expect(reviewPermissions("compliance", noteDetail([stage])).ask).toBe(false);
  });

  it("lets compliance remind and cancel only the requests it asked for, also when Bodha sent the follow-up, and askers any", () => {
    const own = { status: "sent", sent_by: "officer-1", asked_by: "officer-1", questions: [] } as unknown as AddendumRequestView;
    const sent = noteDetail([], { requests: [own] });
    expect(reviewPermissions("compliance", sent, "officer-1").remind).toBe(true);
    expect(reviewPermissions("compliance", sent, "officer-1").cancelRequest).toBe(true);
    expect(reviewPermissions("compliance", sent, "officer-2").remind).toBe(false);
    expect(reviewPermissions("compliance", sent).cancelRequest).toBe(false);
    expect(reviewPermissions("coder", sent, "coder-1").remind).toBe(true);
    expect(reviewPermissions("biller", sent, "officer-1").remind).toBe(false);
    const followUp = { ...own, sent_by: null } as AddendumRequestView;
    expect(reviewPermissions("compliance", noteDetail([], { requests: [followUp] }), "officer-1").remind).toBe(true);
  });

  it("offers Ask again on an expired request only while no request is open", () => {
    const expired = { status: "expired", sent_by: "coder-1", questions: [] } as unknown as AddendumRequestView;
    const open = { ...expired, status: "sent" } as AddendumRequestView;
    expect(reviewPermissions("coder", noteDetail([], { requests: [expired] })).askAgain).toBe(true);
    expect(reviewPermissions("coder", noteDetail([], { requests: [expired, open] })).askAgain).toBe(false);
    expect(reviewPermissions("biller", noteDetail([], { requests: [expired] })).askAgain).toBe(false);
    expect(withPracticeLimits(reviewPermissions("coder", noteDetail([], { requests: [expired] })), false).askAgain).toBe(false);
  });

  it("takes Ask for addendum away when the practice's service tier leaves out questions for providers", () => {
    const allowed = reviewPermissions("coder", noteDetail([]));
    expect(withPracticeLimits(allowed, true).ask).toBe(true);
    expect(withPracticeLimits(allowed, false)).toEqual({ ...allowed, ask: false });
  });
});
