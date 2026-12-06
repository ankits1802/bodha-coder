import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import type { UploadResult } from "@/lib/api/types";
import { newEntry, type UploadEntry } from "../uploadEntries";
import { mergedResult, sendInChunks } from "../uploadSending";

function entry(index: number): UploadEntry {
  const file = new File([`%PDF ${index}`], `visit-${index}.pdf`, { type: "application/pdf" });
  return { ...newEntry(file, `file-${index}`), providerId: "prov-a", serviceDate: "2026-01-01", placeCode: "11", billed: "99213" };
}

function accepted(form: FormData, batchIds: string[]): UploadResult {
  const names = (form.getAll("files") as File[]).map((file) => file.name);
  return { batch_id: batchIds[0] ?? null, batch_ids: batchIds, accepted: names, duplicates: [] };
}

const DAY = Array.from({ length: 60 }, (_, index) => entry(index));
const noWait = async () => undefined;

describe("sendInChunks", () => {
  it("sends a day of 60 notes in three requests, the later ones adding to the batch the first opened", async () => {
    const upload = vi.fn(async (form: FormData) => accepted(form, ["batch-1"]));
    const onSent = vi.fn();
    await sendInChunks("Established patient", DAY, { upload, onSent, continuing: [], wait: noWait });
    const forms = upload.mock.calls.map(([form]) => form);
    expect(forms.map((form) => form.getAll("files").length)).toEqual([25, 25, 10]);
    expect(forms.map((form) => form.getAll("continue_batches"))).toEqual([[], ["batch-1"], ["batch-1"]]);
    expect(onSent.mock.calls.map(([chunk]) => chunk.length)).toEqual([25, 25, 10]);
  });

  it("resumes from the batches of the last request that went through", async () => {
    const upload = vi.fn(async (form: FormData) => accepted(form, ["batch-2"]));
    await sendInChunks("Established patient", DAY.slice(0, 3), { upload, onSent: vi.fn(), continuing: ["batch-1"], wait: noWait });
    expect(upload.mock.calls[0]?.[0].getAll("continue_batches")).toEqual(["batch-1"]);
  });

  it("stops at a refused request and keeps the notes after it unsent", async () => {
    const upload = vi
      .fn<(form: FormData) => Promise<UploadResult>>()
      .mockImplementationOnce(async (form) => accepted(form, ["batch-1"]))
      .mockRejectedValueOnce(new ApiError(422, "invalid", "visit-55.pdf is larger than 40 MB"));
    const onSent = vi.fn();
    await expect(sendInChunks("Established patient", DAY, { upload, onSent, continuing: [], wait: noWait })).rejects.toMatchObject({ status: 422 });
    expect(onSent).toHaveBeenCalledTimes(1);
  });
});

describe("mergedResult", () => {
  it("adds up what each request accepted and names every batch once", () => {
    const first: UploadResult = { batch_id: "b1", batch_ids: ["b1"], accepted: ["a.pdf"], duplicates: [] };
    const second: UploadResult = { batch_id: "b1", batch_ids: ["b1", "b2"], accepted: ["b.pdf"], duplicates: ["c.pdf"] };
    expect(mergedResult(mergedResult(null, first), second)).toEqual({
      batch_id: "b1",
      batch_ids: ["b1", "b2"],
      accepted: ["a.pdf", "b.pdf"],
      duplicates: ["c.pdf"],
    });
  });
});
