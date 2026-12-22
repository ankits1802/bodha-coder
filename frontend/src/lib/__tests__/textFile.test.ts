import { describe, expect, it } from "vitest";
import { readTextFile } from "../textFile";

describe("reading a text file", () => {
  it("keeps accented letters of a file saved in UTF-8", async () => {
    const bytes = new Uint8Array([0x4e, 0x75, 0xc3, 0xb1, 0x65, 0x7a]);
    expect(await readTextFile(new Blob([bytes]))).toBe("Nu\u00f1ez");
  });

  it("keeps accented letters of a file saved in the Windows encoding", async () => {
    const bytes = new Uint8Array([0x4e, 0x75, 0xf1, 0x65, 0x7a, 0x2c, 0x52, 0x65, 0x6e, 0xe9]);
    expect(await readTextFile(new Blob([bytes]))).toBe("Nu\u00f1ez,Ren\u00e9");
  });
});
