import { describe, expect, it } from "vitest";
import { LOOSE_FILES, areMonths, folderOf, folderState, folderSummaries, leftOutTotals, sendable, toCheck } from "../projectFolders";
import { newEntry, type UploadEntry } from "../uploadEntries";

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
  it("names each file's folder by its parent and keeps loose files apart", () => {
    expect(folderOf(fileIn("Ortiz/2025-01/a.pdf"))).toBe("2025-01");
    expect(folderOf(fileIn("2025-02/b.pdf"))).toBe("2025-02");
    expect(folderOf(fileIn("c.pdf"))).toBe(LOOSE_FILES);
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

  it("leaves out read files whose billed codes are outside the project's codes and counts them", () => {
    const entries = [entry("2025-01/a.pdf"), entry("2025-01/b.pdf", { billed: "99309" }), entry("2025-01/c.pdf", { billed: null })];

    const summaries = folderSummaries(entries, ["99310"]);

    expect(sendable(entries, ["99310"]).map((item) => item.id)).toEqual(["2025-01/a.pdf"]);
    expect(sendable(entries, null)).toHaveLength(3);
    expect(leftOutTotals(summaries)).toEqual({ refused: 0, uploaded: 0, sameVisit: 0, noCodeSet: 0, outside: 2 });
    expect(summaries.map(folderState)).toEqual([{ kind: "outside", count: 2 }]);
  });

  it("leaves out a file dated where no code set reaches and counts it in its folder", () => {
    const gap = { serviceDate: "2022-03-14", reason: "Visit levels before 1 Jan 2023 follow the older E/M rules" };
    const old = entry("2022-03/a.pdf", { serviceDate: "2022-03-14", codeSetGap: gap });

    const summaries = folderSummaries([old, entry("2022-03/b.pdf")], null);

    expect(toCheck([old])).toEqual([]);
    expect(leftOutTotals(summaries)).toEqual({ refused: 0, uploaded: 0, sameVisit: 0, noCodeSet: 1, outside: 0 });
    expect(summaries.map(folderState)).toEqual([{ kind: "noCodeSet", count: 1 }]);
  });

  it("counts a file left out on page one as too large or unreadable, never as outside the project's codes", () => {
    const large = entry("2025-01/a.pdf", { pageOne: "refused", refusal: "Too large: 52 MB, limit 40 MB", billed: null });
    const locked = entry("2025-01/b.pdf", { pageOne: "refused", refusal: "b.pdf is password protected; save it without a password" });

    const summaries = folderSummaries([large, locked, entry("2025-01/c.pdf")], ["99310"]);

    expect(leftOutTotals(summaries)).toEqual({ refused: 2, uploaded: 0, sameVisit: 0, noCodeSet: 0, outside: 0 });
    expect(summaries.map(folderState)).toEqual([{ kind: "refused", count: 2 }]);
    expect(toCheck([large, locked])).toEqual([]);
  });

  it("keeps a row with a mistyped code in the upload so it can be fixed rather than left out", () => {
    const mistyped = entry("2025-01/a.pdf", { billed: "9931" });
    expect(sendable([mistyped], ["99310"])).toEqual([mistyped]);
    expect(folderSummaries([mistyped], ["99310"]).map(folderState)).toEqual([{ kind: "check", count: 1 }]);
  });

  it("lists only the included rows that still need a provider, date, place or a code fixed", () => {
    const missing = entry("2025-01/a.pdf", { placeCode: "" });
    const fix = entry("2025-01/b.pdf", { billed: "9931" });
    const duplicate = entry("2025-01/c.pdf", { serverDuplicate: true, placeCode: "" });

    expect(toCheck([missing, fix, duplicate, entry("2025-01/d.pdf")])).toEqual([missing, fix]);
  });
});
