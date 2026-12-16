import { describe, expect, it } from "vitest";
import { parseCodeList } from "../validation";

describe("parseCodeList", () => {
  it("reads the U category codes for emergency use as diagnosis codes", () => {
    expect(parseCodeList("U07.1, u09.9; I10")).toEqual({ codes: ["U07.1", "U09.9", "I10"], invalid: [] });
  });

  it("still refuses a code that is not shaped like one", () => {
    expect(parseCodeList("UX7.1, 9921")).toEqual({ codes: [], invalid: ["UX7.1", "9921"] });
  });
});
