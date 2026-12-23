import { describe, expect, it } from "vitest";
import { pageRuns } from "../pageRuns";

describe("pageRuns", () => {
  it("writes pages in order as runs", () => {
    expect(pageRuns([8, 9, 10, 14])).toBe("8–10, 14");
    expect(pageRuns([4, 2, 3])).toBe("2–4");
    expect(pageRuns([3])).toBe("3");
  });
});
