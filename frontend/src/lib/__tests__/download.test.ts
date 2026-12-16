import { describe, expect, it } from "vitest";
import { toCsv } from "../download";

describe("toCsv", () => {
  it("starts every text cell a spreadsheet would run as a formula with an apostrophe", () => {
    const rows = [['=HYPERLINK("https://example.com","Open")'], ["+1"], ["-2"], ["@SUM(A1)"], ["\tTabbed"]];
    expect(toCsv(["Practice"], rows).split("\n")).toEqual([
      "Practice",
      `"'=HYPERLINK(""https://example.com"",""Open"")"`,
      "'+1",
      "'-2",
      "'@SUM(A1)",
      "'\tTabbed",
    ]);
  });

  it("quotes a cell that holds a carriage return, and starts one that begins with it", () => {
    expect(toCsv(["Detail"], [["one\rtwo"], ["\rReturned"]])).toBe('Detail\n"one\rtwo"\n"\'\rReturned"');
  });

  it("leaves numbers, empty cells and plain text as they are", () => {
    expect(toCsv(["Name", "Count", "Note"], [["Lakeside", -3, null], ["Harbor - East", 12, "a-b"]])).toBe(
      "Name,Count,Note\nLakeside,-3,\nHarbor - East,12,a-b",
    );
  });
});
