import { describe, expect, it } from "vitest";
import { formatMegabytes } from "../format";

const MB = 1024 * 1024;

describe("formatMegabytes", () => {
  it.each([
    [1, "0.1 MB"],
    [MB, "1 MB"],
    [MB + 1, "1.1 MB"],
    [52 * MB, "52 MB"],
    [40 * MB + 200 * 1024, "40.2 MB"],
    [1500 * MB, "1,500 MB"],
  ])("shows %i bytes as %s, rounded up to a tenth", (bytes, shown) => {
    expect(formatMegabytes(bytes)).toBe(shown);
  });
});
