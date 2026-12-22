import { describe, expect, it } from "vitest";
import type { ProposedNote } from "@/lib/api/types";
import { cutBefore, joinWithPrevious, leftOutPages, movePage, nearestNotes, pageAsNote, pageRuns, readAs, startingNotes } from "../splitPages";

const NOTES = [[2, 3, 4], [5, 6], [7]];

function proposed(pages: number[], patient: string): ProposedNote {
  return { pages, patient, birth_date: null, service_date: null, provider: null, problems: [] };
}

describe("the pages of a split", () => {
  it("starts from the last split, then from the notes found, then from the whole file", () => {
    expect(startingNotes({ pages: 3, proposed: [proposed([1], "Ana")], chosen: [[1, 2], [3]] })).toEqual([[1, 2], [3]]);
    expect(startingNotes({ pages: 3, proposed: [proposed([3], "Ben"), proposed([1, 2], "Ana")], chosen: [] })).toEqual([[1, 2], [3]]);
    expect(startingNotes({ pages: 3, proposed: [], chosen: [] })).toEqual([[1, 2, 3]]);
  });

  it("cuts a note in two at a page and joins it back", () => {
    const cut = cutBefore(NOTES, 4);
    expect(cut).toEqual([[2, 3], [4], [5, 6], [7]]);
    expect(joinWithPrevious(cut, 1)).toEqual(NOTES);
    expect(cutBefore(NOTES, 5)).toEqual(NOTES);
    expect(joinWithPrevious(NOTES, 0)).toEqual(NOTES);
  });

  it("moves a page to another note, out of every note and back, and drops a note left without pages", () => {
    expect(movePage(NOTES, 7, 1)).toEqual([[2, 3, 4], [5, 6, 7]]);
    expect(movePage(NOTES, 7, null)).toEqual([[2, 3, 4], [5, 6]]);
    expect(movePage(NOTES, 1, 0)).toEqual([[1, 2, 3, 4], [5, 6], [7]]);
    expect(pageAsNote(NOTES, 1)).toEqual([[1], ...NOTES]);
  });

  it("lists the pages in no note", () => {
    expect(leftOutPages(NOTES, 9)).toEqual([1, 8, 9]);
  });

  it("offers the notes on either side of a page", () => {
    expect(nearestNotes(NOTES, 5)).toEqual([0, 2]);
    expect(nearestNotes(NOTES, 2)).toEqual([1]);
    expect(nearestNotes(NOTES, 1)).toEqual([0]);
  });

  it("keeps the patient read for a note with the part that has its first page", () => {
    const ana = proposed([2, 3, 4], "Ana");
    expect(readAs([2, 3], [ana])).toBe(ana);
    expect(readAs([4], [ana])).toBeNull();
  });

  it("writes pages as runs", () => {
    expect(pageRuns([8, 9, 10, 14])).toBe("8–10, 14");
    expect(pageRuns([3])).toBe("3");
  });
});
