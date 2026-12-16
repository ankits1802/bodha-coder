import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import type { FilePreview } from "@/lib/api/types";
import { previewInChunks } from "../previewChunks";
import { held } from "./uploadFixtures";

function pdf(name: string): File {
  return new File([`%PDF ${name}`], name, { type: "application/pdf" });
}

function previewOf(file: File): FilePreview {
  return { file_name: file.name } as FilePreview;
}

const names = (files: File[]) => files.map((file) => file.name);
const noWait = async () => undefined;

describe("previewInChunks", () => {
  it("reads page one 20 files at a time", async () => {
    const files = Array.from({ length: 45 }, (_, index) => pdf(`visit-${index}.pdf`));
    const read = vi.fn(async (chunk: File[]) => chunk.map(previewOf));
    const onRead = vi.fn();
    await previewInChunks(files, read, onRead, { wait: noWait });
    expect(read.mock.calls.map(([chunk]) => chunk.length).sort((first, second) => first - second)).toEqual([5, 20, 20]);
    expect(onRead.mock.calls.flatMap(([chunk]) => names(chunk)).sort()).toEqual(names(files).sort());
  });

  it("halves a request the server refused until the refused file stands alone, keeps why, and reads the others", async () => {
    const files = ["a.pdf", "b.pdf", "c.pdf", "d.pdf"].map(pdf);
    const read = vi.fn(async (chunk: File[]) => {
      if (names(chunk).includes("c.pdf")) throw new ApiError(422, "invalid", "c.pdf is not a PDF or a Word (.docx) file");
      return chunk.map(previewOf);
    });
    const onRead = vi.fn();
    await previewInChunks(files, read, onRead, { wait: noWait });
    expect(read.mock.calls.map(([chunk]) => names(chunk))).toEqual([["a.pdf", "b.pdf", "c.pdf", "d.pdf"], ["a.pdf", "b.pdf"], ["c.pdf", "d.pdf"], ["c.pdf"], ["d.pdf"]]);
    expect(onRead.mock.calls.map(([chunk, outcome]) => [names(chunk), outcome.kind])).toEqual([
      [["a.pdf", "b.pdf"], "read"],
      [["c.pdf"], "refused"],
      [["d.pdf"], "read"],
    ]);
    expect(onRead.mock.calls[1]?.[1]).toEqual({ kind: "refused", reason: "C.pdf is not a PDF or a Word (.docx) file" });
  });

  it("refuses a file too large for one request and names it, without trying it again", async () => {
    const files = [pdf("scan.pdf")];
    const read = vi.fn(async () => {
      throw new ApiError(413, "error", "That file is too large.");
    });
    const onRead = vi.fn();
    await previewInChunks(files, read, onRead, { wait: noWait });
    expect(read).toHaveBeenCalledTimes(1);
    expect(onRead.mock.calls).toEqual([[files, { kind: "refused", reason: "scan.pdf is too large to upload" }]]);
  });

  it("leaves files unread after three failed attempts without splitting them", async () => {
    const files = ["a.pdf", "b.pdf"].map(pdf);
    const read = vi.fn(async () => {
      throw new ApiError(502, "error", "bad gateway");
    });
    const onRead = vi.fn();
    await previewInChunks(files, read, onRead, { wait: noWait });
    expect(read).toHaveBeenCalledTimes(3);
    expect(onRead.mock.calls).toEqual([[files, { kind: "unread" }]]);
  });

  it("sends no further request once stopped, hands the ones in flight the signal that cancels them and reports none", async () => {
    const files = Array.from({ length: 100 }, (_, index) => pdf(`visit-${index}.pdf`));
    const stop = new AbortController();
    const answers = held();
    const read = vi.fn(async (chunk: File[], signal?: AbortSignal) => {
      expect(signal).toBe(stop.signal);
      await answers.wait;
      return chunk.map(previewOf);
    });
    const onRead = vi.fn();

    const reading = previewInChunks(files, read, onRead, { wait: noWait, signal: stop.signal });
    expect(read).toHaveBeenCalledTimes(2);
    stop.abort();
    answers.release();
    await reading;

    expect(read).toHaveBeenCalledTimes(2);
    expect(onRead).not.toHaveBeenCalled();
  });

  it("stops waiting to try a failed request again once stopped", async () => {
    const stop = new AbortController();
    const read = vi.fn(async () => {
      stop.abort();
      throw new ApiError(502, "error", "bad gateway");
    });
    const onRead = vi.fn();

    await previewInChunks([pdf("a.pdf")], read, onRead, { signal: stop.signal });

    expect(read).toHaveBeenCalledTimes(1);
    expect(onRead).not.toHaveBeenCalled();
  });

  it("leaves out the files whose rows were removed before their request went", async () => {
    const files = ["a.pdf", "b.pdf", "c.pdf"].map(pdf);
    const read = vi.fn(async (chunk: File[]) => chunk.map(previewOf));

    await previewInChunks(files, read, vi.fn(), { wait: noWait, keeps: (file) => file.name !== "b.pdf" });

    expect(read.mock.calls.map(([chunk]) => names(chunk))).toEqual([["a.pdf", "c.pdf"]]);
  });
});
