import { describe, expect, it } from "vitest";
import { newEntry } from "../uploadEntries";
import { refusalLine, refusedEntry, refusedFiles, refusedForSize, sizeRefusal } from "../uploadLimits";

const MB = 1024 * 1024;

function pdfOf(name: string, bytes: number): File {
  return new File([new Uint8Array(bytes)], name, { type: "application/pdf" });
}

describe("a file over the upload limit", () => {
  it("is refused with its size and the limit before it is sent", () => {
    expect(sizeRefusal(pdfOf("big.pdf", 1.5 * MB), 1)).toBe("Too large: 1.5 MB, limit 1 MB");
    expect(sizeRefusal(pdfOf("fits.pdf", MB), 1)).toBeNull();
  });

  it("keeps its row, left out with the reason", () => {
    const entry = refusedForSize(newEntry(pdfOf("big.pdf", 2 * MB + 1), "file-1"), 2);
    expect([entry.pageOne, entry.refusal]).toEqual(["refused", "Too large: 2.1 MB, limit 2 MB"]);
    expect(refusedForSize(newEntry(pdfOf("fits.pdf", 10), "file-2"), 2).pageOne).toBe("reading");
  });

  it("is listed after the upload with its name, unless the reason names it already", () => {
    const big = refusedForSize(newEntry(pdfOf("big.pdf", 2 * MB), "file-1"), 1);
    const locked = { ...newEntry(pdfOf("locked.pdf", 10), "file-2"), pageOne: "refused" as const, refusal: "locked.pdf is password protected; save it without a password" };
    const lines = refusedFiles([big, locked, newEntry(pdfOf("fine.pdf", 10), "file-3")]).map(refusalLine);
    expect(lines).toEqual(["big.pdf · Too large: 2 MB, limit 1 MB", "locked.pdf is password protected; save it without a password"]);
  });

  it("is listed once by name when the server's reason starts with the name in sentence case", () => {
    const old = refusedEntry(newEntry(pdfOf("old.pdf", 10), "file-1"), "Old.pdf: No code set for dates of service before 1 Jan 2023");
    expect(refusedFiles([old]).map(refusalLine)).toEqual(["Old.pdf: No code set for dates of service before 1 Jan 2023"]);
  });
});
