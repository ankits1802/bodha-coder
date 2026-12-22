import { describe, expect, it } from "vitest";
import { LOOSE_FILES, areMonths, folderOf, folderState, folderSummaries, leftOutTotals, sendable, toCheck } from "../projectFolders";
import { canStartUpload, newEntry, type UploadEntry } from "../uploadEntries";

function fileIn(path: string): File {
  const file = new File(["%PDF"], path.split("/").at(-1) ?? path, { type: "application/pdf" });
  Object.defineProperty(file, "webkitRelativePath", { value: path });
  return file;
}

function entry(path: string, changes: Partial<UploadEntry> = {}): UploadEntry {
  const placed = { providerId: "provider-1", serviceDate: "2025-01-14", placeCode: "32", pageOne: "read" as const, billed: "99310" };
  return { ...newEntry(fileIn(path), path), ...placed, ...changes };
}

describe("project folders", () => {
  it("leaves out a file whose code read from the note is outside the project's codes", () => {
    const outside = entry("Ortiz/2025-01/a.pdf", { billed: null, noteCode: "99214" });
    const inside = entry("Ortiz/2025-01/b.pdf", { billed: null, noteCode: "99310" });
    expect(sendable([outside, inside], ["99310"]).map((item) => item.id)).toEqual(["Ortiz/2025-01/b.pdf"]);
  });

  it("names each file's folder by its path below the chosen folder and keeps loose files apart", () => {
    expect(folderOf(fileIn("Ortiz/2025-01/a.pdf"))).toBe("2025-01");
    expect(folderOf(fileIn("Ortiz/2025/12/a.pdf"))).toBe("2025/12");
    expect(folderOf(fileIn("2025-02/b.pdf"))).toBe("2025-02");
    expect(folderOf(fileIn("c.pdf"))).toBe(LOOSE_FILES);
  });

  it("keeps the same month of two years apart and still counts year and month folders as months", () => {
    const summaries = folderSummaries([entry("Ortiz/2026/12/a.pdf"), entry("Ortiz/2025/12/b.pdf"), entry("Ortiz/2025/12/c.pdf")], null);

    expect(summaries.map((summary) => [summary.name, summary.notes])).toEqual([
      ["2025/12", 2],
      ["2026/12", 1],
    ]);
    expect(areMonths(summaries)).toBe(true);
    expect(areMonths(folderSummaries([entry("Ortiz/2025/13/a.pdf")], null))).toBe(false);
  });

  it("counts each folder's notes and says what holds it back, month folders in order and loose files last", () => {
    const entries = [
      entry("Ortiz/2025-10/a.pdf"),
      entry("Ortiz/2025-02/b.pdf", { serverDuplicate: true }),
      entry("Ortiz/2025-02/c.pdf"),
      entry("Ortiz/2025-09/d.pdf", { pageOne: "reading" }),
      entry("Ortiz/2025-10/e.pdf", { serviceDate: "" }),
      entry("f.pdf"),
    ];

    const summaries = folderSummaries(entries, null);

    expect(summaries.map((summary) => [summary.name, summary.notes])).toEqual([
      ["2025-02", 2],
      ["2025-09", 1],
      ["2025-10", 2],
      [LOOSE_FILES, 1],
    ]);
    expect(summaries.map(folderState)).toEqual([{ kind: "uploaded", count: 1 }, { kind: "reading" }, { kind: "check", count: 1 }, { kind: "ready" }]);
    expect(areMonths(summaries)).toBe(false);
    expect(areMonths(summaries.slice(0, 3))).toBe(true);
  });

  it("leaves out a read file billed only outside the project's codes and counts it", () => {
    const entries = [entry("2025-01/a.pdf"), entry("2025-01/b.pdf", { billed: "99309" }), entry("2025-01/c.pdf", { billed: "99309, 99310" })];

    const summaries = folderSummaries(entries, ["99310"]);

    expect(sendable(entries, ["99310"]).map((item) => item.id)).toEqual(["2025-01/a.pdf", "2025-01/c.pdf"]);
    expect(sendable(entries, null)).toHaveLength(3);
    expect(leftOutTotals(summaries)).toEqual({ refused: 0, uploaded: 0, several: 0, sameVisit: 0, noCodeSet: 0, outside: 1 });
    expect(summaries.map(folderState)).toEqual([{ kind: "outside", count: 1 }]);
  });

  it("sends a read file with no codes to a project of some codes and lists it to check without holding the upload back", () => {
    const unstated = entry("2025-01/b.pdf", { billed: null });
    const entries = [entry("2025-01/a.pdf"), unstated];

    const summaries = folderSummaries(entries, ["99310"]);

    expect(sendable(entries, ["99310"])).toEqual(entries);
    expect(toCheck(entries, ["99310"])).toEqual([unstated]);
    expect(toCheck(entries, null)).toEqual([]);
    expect(leftOutTotals(summaries).outside).toBe(0);
    expect(summaries.map(folderState)).toEqual([{ kind: "ready" }]);
    expect(canStartUpload(sendable(entries, ["99310"]))).toBe(true);
  });

  it("leaves out a file dated where no code set reaches and counts it in its folder", () => {
    const gap = { serviceDate: "2022-03-14", reason: "Visit levels before 1 Jan 2023 follow the older E/M rules" };
    const old = entry("2022-03/a.pdf", { serviceDate: "2022-03-14", codeSetGap: gap });

    const summaries = folderSummaries([old, entry("2022-03/b.pdf")], null);

    expect(toCheck([old], null)).toEqual([old]);
    expect(leftOutTotals(summaries)).toEqual({ refused: 0, uploaded: 0, several: 0, sameVisit: 0, noCodeSet: 1, outside: 0 });
    expect(summaries.map(folderState)).toEqual([{ kind: "noCodeSet", count: 1 }]);
  });

  it("counts a file left out on page one as too large or unreadable, never as outside the project's codes", () => {
    const large = entry("2025-01/a.pdf", { pageOne: "refused", refusal: "Too large: 52 MB, limit 40 MB", billed: null });
    const locked = entry("2025-01/b.pdf", { pageOne: "refused", refusal: "b.pdf is password protected; save it without a password" });

    const summaries = folderSummaries([large, locked, entry("2025-01/c.pdf")], ["99310"]);

    expect(leftOutTotals(summaries)).toEqual({ refused: 2, uploaded: 0, several: 0, sameVisit: 0, noCodeSet: 0, outside: 0 });
    expect(summaries.map(folderState)).toEqual([{ kind: "refused", count: 2 }]);
    expect(toCheck([large, locked], ["99310"])).toEqual([large, locked]);
  });

  it("holds back a file that may hold several notes and lists it to split, whatever codes it states", () => {
    const several = entry("2025-01/clinic.pdf", { needsSplit: true, billed: "99309" });
    const entries = [several, entry("2025-01/a.pdf")];

    const summaries = folderSummaries(entries, ["99310"]);

    expect(sendable(entries, ["99310"]).map((item) => item.id)).toEqual(["2025-01/a.pdf"]);
    expect(leftOutTotals(summaries)).toEqual({ refused: 0, uploaded: 0, several: 1, sameVisit: 0, noCodeSet: 0, outside: 0 });
    expect(summaries.map(folderState)).toEqual([{ kind: "several", count: 1 }]);
    expect(toCheck(entries, ["99310"])).toEqual([several]);
  });

  it("keeps a row with a mistyped code in the upload so it can be fixed rather than left out", () => {
    const mistyped = entry("2025-01/a.pdf", { billed: "9931" });
    expect(sendable([mistyped], ["99310"])).toEqual([mistyped]);
    expect(folderSummaries([mistyped], ["99310"]).map(folderState)).toEqual([{ kind: "check", count: 1 }]);
  });

  it("lists the rows that still need a provider, date, place or a code fixed, then the rows left out with their actions", () => {
    const uploaded = entry("2025-01/a.pdf", { serverDuplicate: true, placeCode: "" });
    const missing = entry("2025-01/b.pdf", { placeCode: "" });
    const sameVisit = entry("2025-01/c.pdf", { sameVisits: [{ note_id: "note-9", provider_id: "provider-1", service_date: "2025-01-14", file_name: "visit.pdf" }] });
    const fix = entry("2025-01/d.pdf", { billed: "9931" });
    const reading = entry("2025-01/e.pdf", { pageOne: "reading", placeCode: "" });

    expect(toCheck([uploaded, missing, sameVisit, fix, reading, entry("2025-01/f.pdf")], null)).toEqual([missing, fix, uploaded, sameVisit]);
  });

  it("does not list a file outside the project's codes", () => {
    const outside = entry("2025-01/a.pdf", { billed: "99309", serverDuplicate: true });
    expect(toCheck([outside], ["99310"])).toEqual([]);
  });

  it("keeps a note whose page one could not be read in a project of some codes so it can be placed", () => {
    const unread = entry("2025-01/a.pdf", { pageOne: "unread", billed: null, serviceDate: "", placeCode: "" });
    const typedOutside = { ...unread, billed: "99309" };

    expect(sendable([unread], ["99310"])).toEqual([unread]);
    expect(toCheck([unread], ["99310"])).toEqual([unread]);
    expect(folderSummaries([unread], ["99310"]).map(folderState)).toEqual([{ kind: "check", count: 1 }]);
    expect(sendable([typedOutside], ["99310"])).toEqual([]);
    expect(sendable([{ ...unread, billed: "99310" }], ["99310"])).toHaveLength(1);
  });
});
