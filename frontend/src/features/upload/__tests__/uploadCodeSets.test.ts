import { describe, expect, it } from "vitest";
import { formatCalendarDay } from "@/lib/format";
import { codeSetGapOn, withCodeSetGap } from "../uploadCodeSets";
import { entryStatus, includedEntries, newEntry, type UploadEntry } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

const OLDER_RULES = "Visit levels before 1 Jan 2023 follow the older E/M rules";

function row(serviceDate: string, change: Partial<UploadEntry> = {}): UploadEntry {
  const file = new File(["%PDF"], "visit.pdf", { type: "application/pdf" });
  return { ...newEntry(file, "file-1"), providerId: "prov-1", serviceDate, placeCode: "11", billed: "99213", pageOne: "read", ...change };
}

describe("codeSetGapOn", () => {
  it("gives the server's reason for a date before the first date it reads or after the last its code sets cover", () => {
    expect(codeSetGapOn("2022-12-31", CODE_SETS)).toBe(OLDER_RULES);
    expect(codeSetGapOn("2022-09-30", CODE_SETS)).toBe(OLDER_RULES);
    expect(codeSetGapOn("2027-10-01", CODE_SETS)).toBe(`No code set for dates of service after ${formatCalendarDay("2027-09-30", "year")}`);
    expect([codeSetGapOn("2023-01-01", CODE_SETS), codeSetGapOn("2027-09-30", CODE_SETS), codeSetGapOn("2022-13-40", CODE_SETS)]).toEqual([null, null, null]);
  });

  it("names the first code set for a date the visit rules reach but no code set does", () => {
    const later = { ...CODE_SETS, from: "2023-10-01" };
    expect(codeSetGapOn("2023-05-01", later)).toBe(`No code set for dates of service before ${formatCalendarDay("2023-10-01", "year")}`);
    expect(codeSetGapOn("2022-12-31", later)).toBe(OLDER_RULES);
  });
});

describe("withCodeSetGap", () => {
  it("leaves out a row whose edited date has no code set, and takes it back when the date is corrected", () => {
    const edited = withCodeSetGap(row("2022-11-14"), CODE_SETS);
    expect(entryStatus(edited)).toBe("noCodeSet");
    expect(edited.codeSetGap?.reason).toBe(OLDER_RULES);
    expect(includedEntries([edited])).toEqual([]);
    const corrected = withCodeSetGap({ ...edited, serviceDate: "2023-02-14" }, CODE_SETS);
    expect(entryStatus(corrected)).toBe("ready");
  });

  it("keeps the gap page one found for its own date and returns a row with a covered date unchanged", () => {
    const read = row("2022-03-14", { codeSetGap: { serviceDate: "2022-03-14", reason: OLDER_RULES } });
    expect(withCodeSetGap(read, CODE_SETS)).toBe(read);
    const covered = row("2026-11-24");
    expect(withCodeSetGap(covered, CODE_SETS)).toBe(covered);
  });
});
