import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import type { UploadResult } from "@/lib/api/types";
import { newEntry, type UploadEntry } from "../uploadEntries";
import { mergedResult, runOn, sendInChunks } from "../uploadSending";

const RUN = "5b0e6a1c-3f4d-4c2a-9e8b-7d6c5b4a3f21";

function entry(index: number): UploadEntry {
  const file = new File([`%PDF ${index}`], `visit-${index}.pdf`, { type: "application/pdf" });
  return { ...newEntry(file, `file-${index}`), providerId: "prov-a", serviceDate: "2026-01-01", placeCode: "11", billed: "99213" };
}

function accepted(form: FormData, batchIds: string[]): UploadResult {
  const names = (form.getAll("files") as File[]).map((file) => file.name);
  return { batch_id: batchIds[0] ?? null, batch_ids: batchIds, run_id: RUN, accepted: names, duplicates: [], same_visits: [], outside_codes: [] };
}

const DAY = Array.from({ length: 60 }, (_, index) => entry(index));
const noWait = async () => undefined;

function names(form: FormData): string[] {
  return (form.getAll("files") as File[]).map((file) => file.name);
}

describe("sendInChunks", () => {
  it("sends a day of 60 notes in three requests, each naming the same upload run", async () => {
    const upload = vi.fn(async (form: FormData) => accepted(form, ["batch-1"]));
    const onSent = vi.fn();
    await sendInChunks("Established patient", DAY, { upload, place: vi.fn(), onSent, onRefused: vi.fn(), run: RUN, wait: noWait });
    const forms = upload.mock.calls.map(([form]) => form);
    expect(forms.map((form) => form.getAll("files").length)).toEqual([25, 25, 10]);
    expect(forms.map((form) => form.get("upload_run"))).toEqual([RUN, RUN, RUN]);
    expect(onSent.mock.calls.map(([chunk]) => chunk.length)).toEqual([25, 25, 10]);
  });

  it("sends a retry of a request whose answer was lost with the same run, so the server answers as it first did", async () => {
    const upload = vi
      .fn<(form: FormData) => Promise<UploadResult>>()
      .mockRejectedValueOnce(new ApiError(504, "error", "gateway timeout"))
      .mockImplementation(async (form) => accepted(form, ["batch-1"]));
    const onSent = vi.fn();
    await sendInChunks("Established patient", DAY.slice(0, 3), { upload, place: vi.fn(), onSent, onRefused: vi.fn(), run: RUN, wait: noWait });
    const [first, retry] = upload.mock.calls.map(([form]) => form);
    expect(retry).toBe(first);
    expect(first?.get("upload_run")).toBe(RUN);
    expect(onSent).toHaveBeenCalledTimes(1);
  });

  it("finds the one file the server refused, leaves only it out and sends every other note", async () => {
    const refusal = "No code set for dates of service before 1 Jan 2023";
    const upload = vi.fn(async (form: FormData) => {
      if (names(form).includes("visit-31.pdf")) throw new ApiError(422, "invalid", `visit-31.pdf: ${refusal}`);
      return accepted(form, ["batch-1"]);
    });
    const onSent = vi.fn<(chunk: UploadEntry[], result: UploadResult) => void>();
    const onRefused = vi.fn<(entry: UploadEntry, reason: string) => void>();
    await sendInChunks("Established patient", DAY, { upload, place: vi.fn(), onSent, onRefused, run: RUN, wait: noWait });
    const sent = onSent.mock.calls.flatMap(([chunk]) => chunk.map((item) => item.file.name));
    expect(sent).toHaveLength(59);
    expect(sent).not.toContain("visit-31.pdf");
    expect(onRefused).toHaveBeenCalledTimes(1);
    expect(onRefused).toHaveBeenCalledWith(DAY[31], `Visit-31.pdf: ${refusal}`);
  });

  it("stops at a request the server could not take for a reason other than its files", async () => {
    const upload = vi
      .fn<(form: FormData) => Promise<UploadResult>>()
      .mockImplementationOnce(async (form) => accepted(form, ["batch-1"]))
      .mockRejectedValueOnce(new ApiError(409, "conflict", "the upload run was closed"));
    const onSent = vi.fn();
    const sending = sendInChunks("Established patient", DAY, { upload, place: vi.fn(), onSent, onRefused: vi.fn(), run: RUN, wait: noWait });
    await expect(sending).rejects.toMatchObject({ status: 409 });
    expect(onSent).toHaveBeenCalledTimes(1);
  });

  it("names the file when a request of one file is too large for the server to take, and goes on", async () => {
    const upload = vi.fn(async (form: FormData) => {
      if (names(form).includes("visit-7.pdf")) throw new ApiError(413, "error", "That file is too large.");
      return accepted(form, ["batch-1"]);
    });
    const onRefused = vi.fn<(entry: UploadEntry, reason: string) => void>();
    await sendInChunks("Established patient", [entry(7), entry(8)], { upload, place: vi.fn(), onSent: vi.fn(), onRefused, run: RUN, wait: noWait });
    expect(onRefused.mock.calls.map(([refused, reason]) => [refused.file.name, reason])).toEqual([
      ["visit-7.pdf", "visit-7.pdf is too large to upload"],
    ]);
  });

  it("sends nothing more once the screen that started it has gone", async () => {
    const stop = new AbortController();
    const upload = vi.fn(async (form: FormData) => accepted(form, ["batch-1"]));
    const onSent = vi.fn(() => stop.abort());
    const sender = { upload, place: vi.fn(), onSent, onRefused: vi.fn(), run: RUN, signal: stop.signal, wait: noWait };
    await expect(sendInChunks("Established patient", DAY, sender)).rejects.toHaveProperty("name", "AbortError");
    expect(upload).toHaveBeenCalledTimes(1);
  });
});

describe("mergedResult", () => {
  it("adds up what each request accepted and names every batch once", () => {
    const first: UploadResult = { batch_id: "b1", batch_ids: ["b1"], run_id: RUN, accepted: ["a.pdf"], duplicates: [], same_visits: [], outside_codes: [] };
    const second: UploadResult = { batch_id: "b1", batch_ids: ["b1", "b2"], run_id: RUN, accepted: ["b.pdf"], duplicates: ["c.pdf"], same_visits: ["d.pdf"], outside_codes: ["e.pdf"] };
    expect(mergedResult(mergedResult(null, first), second)).toEqual({
      batch_id: "b1",
      batch_ids: ["b1", "b2"],
      run_id: RUN,
      accepted: ["a.pdf", "b.pdf"],
      duplicates: ["c.pdf"],
      same_visits: ["d.pdf"],
      outside_codes: ["e.pdf"],
    });
  });
});

describe("runOn", () => {
  const newId = () => "run-new";

  it("keeps the run and the notes it has sent while the practice day is the one it started on", () => {
    const run = { id: "run-1", sent: 25, day: "2026-12-14" };
    expect(runOn(run, "2026-12-14", newId)).toBe(run);
  });

  it("starts a run with nothing sent on another practice day, or when there is none", () => {
    expect(runOn({ id: "run-1", sent: 25, day: "2026-12-14" }, "2026-12-15", newId)).toEqual({ id: "run-new", sent: 0, day: "2026-12-15" });
    expect(runOn(null, "2026-12-15", newId)).toEqual({ id: "run-new", sent: 0, day: "2026-12-15" });
  });
});
