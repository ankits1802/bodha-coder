import { describe, expect, it } from "vitest";
import { chunked, UPLOAD_CHUNK, uploadChunks } from "../uploadChunks";
import { newEntry, type UploadEntry } from "../uploadEntries";

function entry(id: string, serviceDate: string, providerId = "prov-a"): UploadEntry {
  const file = new File([`%PDF ${id}`], `${id}.pdf`, { type: "application/pdf" });
  return { ...newEntry(file, id), providerId, serviceDate, placeCode: "11" };
}

function many(count: number, serviceDate: string, prefix: string): UploadEntry[] {
  return Array.from({ length: count }, (_, index) => entry(`${prefix}-${index}`, serviceDate));
}

describe("chunked", () => {
  it("cuts a long list at the file limit", () => {
    const items = Array.from({ length: 45 }, (_, index) => index);
    expect(chunked(items, () => 1, { files: 20, bytes: 1_000 }).map((chunk) => chunk.length)).toEqual([20, 20, 5]);
  });

  it("cuts at the byte limit and sends a file larger than the limit on its own", () => {
    expect(chunked([8, 8, 8, 30, 1], (size) => size, { files: 10, bytes: 20 })).toEqual([[8, 8], [8], [30], [1]]);
  });
});

describe("uploadChunks", () => {
  it("sends the oldest date of service first, one provider and place after another", () => {
    const entries = [entry("late-1", "2026-01-02"), entry("early-b", "2026-01-01", "prov-b"), entry("early-a", "2026-01-01"), entry("late-2", "2026-01-02")];
    expect(uploadChunks(entries).map((chunk) => chunk.map((item) => item.id))).toEqual([["early-a", "early-b", "late-1", "late-2"]]);
  });

  it("starts a new request rather than split a day that fits in one", () => {
    expect(UPLOAD_CHUNK).toEqual({ files: 25, bytes: 25 * 1024 * 1024 });
    const chunks = uploadChunks([...many(24, "2026-01-01", "first"), ...many(10, "2026-01-02", "second")]);
    expect(chunks.map((chunk) => chunk.length)).toEqual([24, 10]);
    expect(chunks[1]?.every((item) => item.serviceDate === "2026-01-02")).toBe(true);
  });

  it("splits only a day with more notes than one request holds", () => {
    expect(uploadChunks(many(60, "2026-01-01", "busy")).map((chunk) => chunk.length)).toEqual([25, 25, 10]);
  });
});
