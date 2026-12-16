import { describe, expect, it } from "vitest";
import { nextToReview, noteHref } from "../queueRules";
import { batchSection, folderSection } from "../queueSections";
import { BATCH, NOVEMBER, OCTOBER, ROW } from "./fixtures";

describe("links from the queue to a note", () => {
  it("name the grouping, the folder the note sits in and the Batch filter", () => {
    expect(noteHref("note-1", { lane: "coder", grouping: "month", section: "2026-11", batch: "run-1" })).toBe("/notes/note-1?lane=coder&folders=month&folder=2026-11&batch=run-1");
    expect(noteHref("note-1", { grouping: "week", section: "2026-11-23" })).toBe("/notes/note-1?folders=week&folder=2026-11-23");
  });

  it("name the open batch when grouped by upload, and no folder", () => {
    expect(noteHref("note-1", { grouping: "upload", section: "earlier", batch: "earlier" })).toBe("/notes/note-1?folders=upload&batch=earlier");
    expect(noteHref("note-1", { project: "project-1", grouping: "upload", section: "run-3" })).toBe("/notes/note-1?project=project-1&folders=upload&batch=run-3");
  });

  it("name no grouping when none is given", () => {
    expect(noteHref("note-1", { project: "project-1" })).toBe("/notes/note-1?project=project-1");
  });
});

describe("the note Review next opens", () => {
  const months = [folderSection({ ...NOVEMBER, next_note_id: null }, "month"), folderSection({ ...OCTOBER, next_note_id: "note-9" }, "month")];

  it("is the first ready row of the open section", () => {
    expect(nextToReview([{ ...ROW, status: "reading" }, { ...ROW, id: "note-2" }], "2026-11", months)).toEqual({ id: "note-2", section: "2026-11" });
  });

  it("is otherwise the next note of the first section that has one, inside that section", () => {
    expect(nextToReview([{ ...ROW, status: "reading" }], "2026-11", months)).toEqual({ id: "note-9", section: "2026-10" });
    expect(nextToReview([], null, [batchSection(BATCH)])).toEqual({ id: "note-1", section: "run-1" });
    expect(nextToReview([], null, [])).toBeNull();
  });
});
