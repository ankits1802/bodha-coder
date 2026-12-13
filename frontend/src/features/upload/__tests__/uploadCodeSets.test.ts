import { describe, expect, it } from "vitest";
import { formatCalendarDay } from "@/lib/format";
import { codeSetGapOn, withCodeSetGap } from "../uploadCodeSets";
import { entryStatus, includedEntries, newEntry, type UploadEntry } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

const RANGE = { from: "2023-01-01", through: "2027-09-30" };

function row(serviceDate: string, change: Partial<UploadEntry> = {}): UploadEntry {
  const file = new File(["%PDF"], "visit.pdf", { type: "application/pdf" });
  return { ...newEntry(file, "file-1"), providerId: "prov-1", serviceDate, placeCode: "11", billed: "99213", pageOne: "read", ...change };
}

describe("codeSetGapOn", () => {
  it("names the first or last date of service the server's code sets cover", () => {
    expect(codeSetGapOn("2022-12-31", RANGE)).toBe("No code set for dates of service before 1 Jan 2023");
    expect(codeSetGapOn("2027-10-01", RANGE)).toBe(`No code set for dates of service after ${formatCalendarDay("2027-09-30", "year")}`);
    expect([codeSetGapOn("2023-01-01", RANGE), codeSetGapOn("2027-09-30", RANGE), codeSetGapOn("2022-13-40", RANGE)]).toEqual([null, null, null]);
  });
});

describe("withCodeSetGap", () => {
  it("leaves out a row whose edited date has no code set, and takes it back when the date is corrected", () => {
    const edited = withCodeSetGap(row("2022-11-14"), RANGE);
    expect(entryStatus(edited)).toBe("noCodeSet");
    expect(edited.codeSetGap?.reason).toBe("No code set for dates of service before 1 Jan 2023");
    expect(includedEntries([edited])).toEqual([]);
    const corrected = withCodeSetGap({ ...edited, serviceDate: "2023-02-14" }, RANGE);
    expect(entryStatus(corrected)).toBe("ready");
  });

  it("keeps the gap page one found for its own date and returns a row with a covered date unchanged", () => {
    const read = row("2022-03-14", { codeSetGap: { serviceDate: "2022-03-14", reason: "No code set for dates of service in fiscal year 2022" } });
    expect(withCodeSetGap(read, CODE_SETS)).toBe(read);
    const covered = row("2026-11-24");
    expect(withCodeSetGap(covered, CODE_SETS)).toBe(covered);
  });
});
