import { describe, expect, it, vi } from "vitest";
import type { PlacedParts, UploadResult } from "@/lib/api/types";
import { entryStatus, includedEntries, withDuplicates } from "../../uploadEntries";
import { NOTHING_SENT, sendInChunks } from "../../uploadSending";
import { sendableEntry } from "../../__tests__/uploadFixtures";
import { leftOutParts, openParts, partGroups } from "../partEntries";
import { heldFile, partEntry, SPLIT_FILE } from "./splitFixtures";

describe("the notes of a split file in the upload table", () => {
  it("lists only the notes that have no outcome yet", () => {
    const [first, second] = SPLIT_FILE.parts;
    const half = heldFile({ parts: [{ ...first!, outcome: "note", note_id: "note-1" }, second!] });
    expect(openParts(half).map(({ part }) => [part.id, part.original, part.pages])).toEqual([["part-2", "clinic.pdf", [4]]]);
  });

  it("does not take two notes of the same name from two files for one", () => {
    const one = partEntry("part-1");
    const other = { ...partEntry("part-9"), file: one.file };
    expect(withDuplicates([one, other]).map((entry) => entry.duplicate)).toEqual([false, false]);
  });

  it("asks for at most twenty notes of one file at a time", () => {
    const entries = Array.from({ length: 45 }, (_, index) => partEntry(`part-${index}`));
    expect(partGroups(entries).map((group) => group.entries.length)).toEqual([20, 20, 5]);
  });

  it("sends a note of a split by its part and an ordinary file by its bytes", async () => {
    const upload = vi.fn(async (): Promise<UploadResult> => NOTHING_SENT);
    const place = vi.fn<(sourceId: string, body: PlacedParts) => Promise<UploadResult>>().mockResolvedValue(NOTHING_SENT);
    const sender = { upload, place, onSent: vi.fn(), onRefused: vi.fn(), run: "run-1" };

    await sendInChunks("Established patient", [sendableEntry(1), partEntry("part-1")], sender);

    expect(upload).toHaveBeenCalledTimes(1);
    expect(place).toHaveBeenCalledExactlyOnceWith("source-1", {
      parts: [{ part_id: "part-1", billed: "99213", visit_type: null, provider_id: "prov-a", service_date: "2026-11-20", place_code: "11", payer: null, upload_anyway: false }],
      visit_type: "Established patient",
      upload_run: "run-1",
    });
  });

  it("records why a note of a split was left out, so its file does not wait for ever", () => {
    const sent = partEntry("part-1");
    const held = partEntry("part-2", { serverDuplicate: true });
    const outside = partEntry("part-3");
    const waiting = partEntry("part-4", { pageOne: "refused" });

    const left = leftOutParts([sent, held, outside, waiting, sendableEntry(1)], includedEntries([sent]));

    expect(left).toEqual([
      {
        sourceId: "source-1",
        parts: [
          { part_id: "part-2", upload_anyway: false, leave_out: "already_uploaded" },
          { part_id: "part-3", upload_anyway: false, leave_out: "outside_codes" },
        ],
      },
    ]);
  });

  it("records a note the person removed from the table as removed", () => {
    const sent = partEntry("part-1");
    expect(leftOutParts([sent], [sent], [partEntry("part-2")])).toEqual([
      { sourceId: "source-1", parts: [{ part_id: "part-2", upload_anyway: false, leave_out: "removed" }] },
    ]);
  });

  it("keeps a file that may hold several notes out of the upload until it is split", () => {
    const entry = { ...sendableEntry(1), needsSplit: true };
    expect(entryStatus(entry)).toBe("several");
    expect(includedEntries([entry])).toEqual([]);
  });
});
