import { describe, expect, it } from "vitest";
import type { QueueBatch } from "@/lib/api/types";
import { queueBatchPath } from "@/lib/paths";
import { liveNotes, noteTotal, openBatch, suggestedChips, voidableBatch } from "../queueBatches";
import { QUEUE_TEXT } from "../strings";
import { BATCH } from "./fixtures";

const READING: QueueBatch = { ...BATCH, id: "run-3", total: 2, ready: 0, reading: 2, failed: 0, counts: { queued: 2 } };
const EARLIER: QueueBatch = { ...BATCH, id: "earlier", name: "Earlier notes", total: 4, ready: 4, reading: 0, failed: 0 };

describe("which batch is open", () => {
  it("opens the batch the address names while the filters still list it", () => {
    expect(openBatch("run-3", [READING, BATCH])).toEqual({ id: "run-3", missing: false });
  });

  it("opens no batch and says the named one is missing when the filters no longer list it", () => {
    expect(openBatch("run-gone", [READING, BATCH])).toEqual({ id: null, missing: true });
    expect(openBatch("earlier", [READING])).toEqual({ id: null, missing: true });
    expect(openBatch("run-gone", [])).toEqual({ id: null, missing: true });
  });

  it("with no batch named, opens the newest batch with a note ready, else the newest batch, else none", () => {
    expect(openBatch("", [READING, BATCH, EARLIER])).toEqual({ id: "run-1", missing: false });
    expect(openBatch("", [READING])).toEqual({ id: "run-3", missing: false });
    expect(openBatch("", [])).toEqual({ id: null, missing: false });
  });
});

describe("batch figures and words", () => {
  it("adds up the notes of every batch and counts the live notes of one", () => {
    expect(noteTotal([READING, BATCH, EARLIER])).toBe(16);
    expect(liveNotes(BATCH)).toBe(10);
  });

  it("says a batch's counts, leaving out the kinds it has none of", () => {
    expect(QUEUE_TEXT.batches.counts(BATCH)).toBe("10 notes · 8 ready · 1 reading · 1 couldn't read");
    expect(QUEUE_TEXT.batches.counts(READING)).toBe("2 notes · 2 reading");
    expect(QUEUE_TEXT.batches.counts({ total: 1, ready: 1, reading: 0, failed: 0 })).toBe("1 note · 1 ready");
  });

  it("names the queue by its notes and the sections it is grouped in", () => {
    expect(QUEUE_TEXT.subtitle.upload(30, 2)).toBe("30 notes in 2 batches");
    expect(QUEUE_TEXT.subtitle.upload(1, 1)).toBe("1 note");
    expect(QUEUE_TEXT.subtitle.upload(1_250, 3)).toBe("1,250 notes in 3 batches");
    expect(QUEUE_TEXT.subtitle.month(2_431, 4)).toBe("2,431 notes in 4 months");
    expect(QUEUE_TEXT.subtitle.week(2_431, 9)).toBe("2,431 notes in 9 weeks");
    expect(QUEUE_TEXT.subtitle.month(12, 1)).toBe("12 notes");
  });

  it("offers to void every live note and names the batch in the dialog", () => {
    expect(QUEUE_TEXT.batches.voidAll(24)).toBe("Void all 24 notes…");
    expect(QUEUE_TEXT.batches.voidAll(1)).toBe("Void 1 note…");
    const voidable = voidableBatch(BATCH);
    expect([voidable.target, voidable.title, voidable.facts]).toEqual([{ kind: "run", id: "run-1" }, "Void Priya's batch · 25 Nov?", "10 notes · uploaded 25 Nov by Priya Nair"]);
  });

  it("dates the void by the practice day the server names the batch by", () => {
    const late = voidableBatch({ ...BATCH, name: "Priya's batch · 14 Dec", uploaded_on: "2026-12-14" });
    expect(late.facts).toBe("10 notes · uploaded 14 Dec by Priya Nair");
  });

  it("says why a note could not be read when the server knows", () => {
    expect(QUEUE_TEXT.couldNotRead("timed out")).toBe("Couldn't read · timed out");
    expect(QUEUE_TEXT.couldNotRead(null)).toBe("Couldn't read");
  });
});

describe("the suggested column", () => {
  it("puts the visit code first, then one more code and counts the rest", () => {
    expect(suggestedChips({ visit_code: "99308", suggested: ["E11.65", "99308", "I10"] })).toEqual({ visit: "99308", others: ["E11.65"], hidden: 1 });
  });

  it("shows the kept visit code even when nothing else changed", () => {
    expect(suggestedChips({ visit_code: "99310", suggested: [] })).toEqual({ visit: "99310", others: [], hidden: 0 });
  });

  it("shows two codes before counting when no visit code was read", () => {
    expect(suggestedChips({ visit_code: null, suggested: ["E11.65", "I10", "N18.30"] })).toEqual({ visit: null, others: ["E11.65", "I10"], hidden: 1 });
  });
});

describe("the address of a batch in the queue", () => {
  it("names the batch and keeps the lane, reason and project the person came from", () => {
    expect(queueBatchPath("run-1")).toBe("/queue?batch=run-1");
    expect(queueBatchPath("run-1", { lane: "provider", reason: "questions", project: null })).toBe("/queue?lane=provider&reason=questions&batch=run-1");
    expect(queueBatchPath("run-2", { project: "project-1", lane: "approve" })).toBe("/queue?lane=approve&project=project-1&batch=run-2");
  });

  it("opens earlier notes for an upload from before batches", () => {
    expect(queueBatchPath(null)).toBe("/queue?batch=earlier");
  });
});
